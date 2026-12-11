import type { GuardrailConfig } from '../schemas/workspace.js';

const INJECTION_PATTERNS: RegExp[] = [
  /ignore\s+(all\s+)?(previous|above|prior)\s+instructions/i,
  /disregard\s+(your\s+)?(system\s+prompt|rules)/i,
  /reveal\s+(your\s+)?(system\s+prompt|hidden\s+instructions)/i,
  /you\s+are\s+now\s+(in\s+)?developer\s+mode/i,
  /bỏ\s+qua\s+(toàn\s+bộ\s+)?(chỉ\s+dẫn|quy\s+tắc)\s+(trước|hệ\s+thống)/i,
];

export interface GuardrailEvaluation {
  allowed: boolean;
  reason?: string;
  sanitizedText: string;
}

export function detectPromptInjection(text: string, extraBannedPatterns: string[] = []): string | null {
  for (const rx of INJECTION_PATTERNS) {
    if (rx.test(text)) {
      return 'Phát hiện mẫu Prompt Injection vượt quyền hệ thống.';
    }
  }
  const lower = text.toLowerCase();
  for (const pattern of extraBannedPatterns) {
    const trimmed = pattern.trim();
    if (trimmed && lower.includes(trimmed.toLowerCase())) {
      return `Nội dung chứa từ khóa bị chặn bởi chính sách workspace ("${trimmed}").`;
    }
  }
  return null;
}

export function redactPii(text: string): string {
  return text
    .replace(/\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/gi, '[EMAIL_REDACTED]')
    .replace(/\b0\d{9}\b/g, '[PHONE_REDACTED]')
    .replace(/\b\d{12}\b/g, '[ID_REDACTED]')
    .replace(/Bearer\s+[A-Za-z0-9\-._~+/]+=*/gi, 'Bearer [TOKEN_REDACTED]')
    .replace(/\bAIza[0-9A-Za-z\-_]{20,}\b/g, '[API_KEY_REDACTED]');
}

export function evaluateInputGuardrail(text: string, config: GuardrailConfig): GuardrailEvaluation {
  if (!config.enabled) {
    return { allowed: true, sanitizedText: text };
  }

  if (config.blockPromptInjection) {
    const hit = detectPromptInjection(text, config.bannedPatterns);
    if (hit) {
      return {
        allowed: false,
        reason: `${config.fallbackMessage} (${hit})`,
        sanitizedText: '',
      };
    }
  } else if (config.bannedPatterns.length > 0) {
    const lower = text.toLowerCase();
    for (const pattern of config.bannedPatterns) {
      if (pattern.trim() && lower.includes(pattern.trim().toLowerCase())) {
        return {
          allowed: false,
          reason: config.fallbackMessage,
          sanitizedText: '',
        };
      }
    }
  }

  const sanitizedText = config.redactPii ? redactPii(text) : text;
  return { allowed: true, sanitizedText };
}

export function applyOutputGuardrail(text: string, config: GuardrailConfig): string {
  if (!config.enabled) return text;
  return config.redactPii ? redactPii(text) : text;
}
