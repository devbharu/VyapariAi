from __future__ import annotations

import base64
import re
from email.message import EmailMessage
from urllib.parse import quote

from ..base import Connector, ConnectorError, ToolContext, ToolInputError, tool

API = "https://gmail.googleapis.com/gmail/v1/users/me"
EMAIL = re.compile(r"^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$")


class GmailConnector(Connector):
    slug = "gmail"
    name = "Gmail"
    description = "Email yourself reports and look up recent mail."
    icon = "mail"
    scopes = ("openid", "email", "https://www.googleapis.com/auth/gmail.send", "https://www.googleapis.com/auth/gmail.readonly")
    configurable_keys = ("allowed_recipients",)

    def validate_config(self, values: dict) -> dict:
        extra = set(values) - set(self.configurable_keys)
        if extra:
            raise ConnectorError(f"Unknown settings: {', '.join(sorted(extra))}")
        recipients = values.get("allowed_recipients", [])
        if not isinstance(recipients, list) or len(recipients) > 20 or not all(isinstance(r, str) and EMAIL.match(r.strip()) for r in recipients):
            raise ConnectorError("allowed_recipients must be a list of up to 20 valid email addresses.")
        return {"allowed_recipients": sorted({r.strip().lower() for r in recipients})}

    @tool("send_email", "Send an email. Only the shopkeeper's own and approved addresses are accepted.",
          {"type": "object", "properties": {"to": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}},
           "required": ["to", "subject", "body"]}, keywords=("email", "mail", "send", "report", "ईमेल", "ಇಮೇಲ್", "மின்னஞ்சல்"))
    def send_email(self, ctx: ToolContext, args: dict) -> dict:
        allowed = {r.lower() for r in ctx.config.get("allowed_recipients", [])}
        if ctx.account_label:
            allowed.add(ctx.account_label.lower())
        recipient = args["to"].strip().lower()
        if recipient not in allowed:
            raise ToolInputError("That address is not approved. Add it under Integrations > Gmail first.")
        subject = args["subject"]
        if "\r" in subject or "\n" in subject:
            raise ToolInputError("Subject must be a single line.")
        message = EmailMessage()
        message["To"], message["Subject"] = recipient, subject[:200]
        message.set_content(args["body"][:20000])
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        sent = ctx.http.request("POST", f"{API}/messages/send", token=ctx.token, json={"raw": raw})
        return {"summary": f"Email sent to {recipient}", "message_id": sent.get("id")}

    @tool("list_emails", "Search recent emails and return sender, subject, date and a snippet.",
          {"type": "object", "properties": {"query": {"type": "string"}, "max_results": {"type": "integer"}}, "required": []},
          read_only=True, keywords=("email", "mail", "inbox", "unread", "ईमेल", "ಇಮೇಲ್"))
    def list_emails(self, ctx: ToolContext, args: dict) -> dict:
        limit = max(1, min(int(args.get("max_results", 5)), 10))
        found = ctx.http.request("GET", f"{API}/messages", token=ctx.token, params={"q": args.get("query", "")[:200], "maxResults": limit})
        items = []
        for ref in found.get("messages", [])[:limit]:
            msg = ctx.http.request("GET", f"{API}/messages/{quote(ref['id'], safe='')}", token=ctx.token,
                                   params={"format": "metadata", "metadataHeaders": ["Subject", "From", "Date"]})
            headers = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
            items.append({"from": headers.get("From", ""), "subject": headers.get("Subject", ""),
                          "date": headers.get("Date", ""), "snippet": msg.get("snippet", "")})
        return {"summary": f"{len(items)} emails found", "items": items}
