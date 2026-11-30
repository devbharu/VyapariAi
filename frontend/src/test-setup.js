import { afterEach } from 'vitest';
import { cleanup } from '@testing-library/react';

afterEach(() => { cleanup(); localStorage.clear(); sessionStorage.clear(); });

Element.prototype.scrollIntoView = () => {};
globalThis.Audio = class { constructor() { this.paused = true; } play() { setTimeout(() => this.onended?.(), 0); return Promise.resolve(); } pause() {} };
