"""Composition root: the only place concrete classes are wired together."""
from __future__ import annotations

from dataclasses import dataclass

from .agent.agent import VyapariAgent
from .agent.artifacts import ArtifactBuilder
from .agent.audit import AuditRepository
from .agent.catalog import CatalogRepository
from .agent.memory import SessionMemory
from .agent.plan_parser import PlanParser
from .config import Settings
from .connectors.base import HttpClient
from .connectors.crypto import load_key
from .connectors.oauth import google_provider
from .connectors.providers.gmail import GmailConnector
from .connectors.providers.sheets import SheetsConnector
from .connectors.registry import ConnectorRegistry
from .connectors.service import ConnectorService
from .connectors.store import CredentialStore
from .dashboard import DashboardRepository
from .db.database import Database
from .llm.base import LlmClient
from .llm.manager import DynamicLlmClient, LlmConfigStore, LlmManager
from .llm.prompts import PromptBuilder
from .speech.base import SpeechError, SpeechToText, TextToSpeech
from .speech.languages import LanguageRegistry
from .speech.sarvam import SarvamSpeechToText, SarvamTextToSpeech
from .sql.executor import SafeSqlExecutor


@dataclass
class Container:
    settings: Settings
    database: Database
    languages: LanguageRegistry
    agent: VyapariAgent
    dashboard: DashboardRepository
    connectors: ConnectorService
    stt: SpeechToText | None
    tts: TextToSpeech | None
    llm_manager: LlmManager | None = None


def build_llm_manager(settings: Settings) -> LlmManager:
    from cryptography.fernet import Fernet

    key = load_key(settings.credential_key, settings.connections_db_path.parent / "credential.key")
    return LlmManager(settings, LlmConfigStore(settings.connections_db_path, Fernet(key)))


def build_connector_service(settings: Settings, http: HttpClient | None = None) -> ConnectorService:
    from cryptography.fernet import Fernet

    key = load_key(settings.credential_key, settings.connections_db_path.parent / "credential.key")
    registry = ConnectorRegistry().register(GmailConnector()).register(SheetsConnector())
    return ConnectorService(
        registry=registry, store=CredentialStore(settings.connections_db_path, Fernet(key)),
        providers={"google": google_provider(settings.google_client_id, settings.google_client_secret)},
        http=http or HttpClient(), redirect_uri=f"{settings.public_api_url}/api/connectors/oauth/callback",
        state_secret=key.decode(),
    )


def build_container(settings: Settings, *, llm: LlmClient | None = None, stt: SpeechToText | None = None,
                    tts: TextToSpeech | None = None, connectors: ConnectorService | None = None,
                    llm_manager: LlmManager | None = None) -> Container:
    database = Database(settings.db_path)
    database.initialise()
    connectors = connectors or build_connector_service(settings)
    llm_manager = llm_manager or build_llm_manager(settings)
    executor = SafeSqlExecutor(database, settings.sql_max_rows, settings.sql_timeout_ms)
    agent = VyapariAgent(
        llm=llm or DynamicLlmClient(llm_manager), executor=executor, prompts=PromptBuilder(), parser=PlanParser(),
        catalog=CatalogRepository(database), audit=AuditRepository(database), artifacts=ArtifactBuilder(),
        memory=SessionMemory(), connectors=connectors,
    )
    return Container(settings, database, LanguageRegistry(settings.default_language), agent,
                     DashboardRepository(database), connectors,
                     stt if stt is not None else _optional(SarvamSpeechToText, settings),
                     tts if tts is not None else _optional(SarvamTextToSpeech, settings),
                     llm_manager)


def _optional(factory, settings):
    try:
        return factory(settings)
    except SpeechError:  # missing SARVAM_API_KEY: the app still runs, voice endpoints report it
        return None
