import { z } from 'zod';

export const McpConnectorManifestSchema = z.object({
  id: z.string().min(1),
  name: z.string().min(1),
  endpointUrl: z.string().url(),
  transport: z.enum(['streamable_http', 'sse']).default('streamable_http'),
  authSecretRef: z.string().min(1, 'Bắt buộc dùng secret_ref thay cho token plaintext'),
  allowedTools: z.array(z.string().min(1)).default([]),
  enabled: z.boolean().default(true),
});

export type McpConnectorManifest = z.infer<typeof McpConnectorManifestSchema>;

const PRIVATE_IP_PATTERNS = [
  /^127\./,
  /^10\./,
  /^192\.168\./,
  /^169\.254\./,
  /^172\.(1[6-9]|2\d|3[0-1])\./,
  /^0\.0\.0\.0$/,
  /^::1$/,
];

export interface EndpointValidationResult {
  valid: boolean;
  reason?: string;
}

/**
 * Kiểm tra an toàn endpoint MCP trước khi cho phép đăng ký/gọi từ workspace.
 * Chặn HTTP thuần ở production và chặn SSRF tới IP nội bộ nếu không nằm trong whitelist.
 */
export function validateMcpEndpoint(
  rawUrl: string,
  options: { allowLocalDev?: boolean; allowedHosts?: string[] } = {},
): EndpointValidationResult {
  let parsed: URL;
  try {
    parsed = new URL(rawUrl);
  } catch {
    return { valid: false, reason: 'URL không hợp lệ.' };
  }

  if (parsed.username || parsed.password || parsed.hash) return { valid: false, reason: 'Invalid MCP endpoint.' };
  const host = parsed.hostname.toLowerCase().replace(/\.$/, '').replace(/^\[|\]$/g, '');
  const isLocalHost = host === 'localhost' || host === '127.0.0.1' || host === '::1';
  if ((isLocalHost || host.endsWith('.localhost')) && !options.allowLocalDev) return { valid: false, reason: 'Loopback MCP endpoint.' };
  if (!isLocalHost && (PRIVATE_IP_PATTERNS.some((rx) => rx.test(host)) || /^(?:f[cd][0-9a-f]{2}|fe[89ab][0-9a-f]|ff[0-9a-f]{2}):/.test(host) || host.startsWith('::'))) return { valid: false, reason: 'Non-public MCP endpoint.' };
  const isAllowedHost = (options.allowedHosts ?? []).map((h) => h.toLowerCase()).includes(host);

  if (parsed.protocol !== 'https:') {
    if (!(options.allowLocalDev && isLocalHost && parsed.protocol === 'http:')) {
      return { valid: false, reason: 'MCP endpoint bắt buộc dùng HTTPS ở production.' };
    }
  }

  if (!isAllowedHost) {
    if (!isLocalHost && PRIVATE_IP_PATTERNS.some((rx) => rx.test(host))) {
      return { valid: false, reason: 'Chặn SSRF: không cho phép trỏ tới địa chỉ IP nội bộ ngoài whitelist.' };
    }
    if ((options.allowedHosts?.length ?? 0) > 0) {
      return { valid: false, reason: `Host "${host}" chưa nằm trong allowlist của nền tảng.` };
    }
  }

  return { valid: true };
}
