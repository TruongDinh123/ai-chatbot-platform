import { Router } from 'express';
import { z } from 'zod';
import type { WorkspaceRuntimeManager } from '@platform/adk-core';
import { HttpError } from '../middleware/errorHandler.js';

const ChatRequestBodySchema = z.object({
  sessionId: z.string().min(1).default('playground-session'),
  message: z.string().min(1, 'Tin nhắn không được để trống'),
  useDraft: z.boolean().optional(),
});

export function createChatRouter(runtimeManager: WorkspaceRuntimeManager): Router {
  const router = Router();

  router.post('/w/:workspaceId/chat', async (req, res, next) => {
    try {
      const body = ChatRequestBodySchema.parse(req.body);
      const userId = String(req.header('x-user-id') ?? 'local-playground-user');
      const rolesHeader = req.header('x-user-roles');
      const roles = rolesHeader
        ? rolesHeader.split(',').map((r) => r.trim()).filter(Boolean)
        : ['admin'];

      const wantsStream =
        req.query.stream === '1' ||
        (req.header('accept') ?? '').includes('text/event-stream');

      if (!process.env.GEMINI_API_KEY && !process.env.GOOGLE_API_KEY) {
        if (wantsStream) {
          res.setHeader('Content-Type', 'text/event-stream; charset=utf-8');
          res.setHeader('Cache-Control', 'no-cache');
          res.setHeader('Connection', 'keep-alive');
          res.write(
            `data: ${JSON.stringify({
              type: 'error',
              message: 'Chưa cấu hình GEMINI_API_KEY trong biến môi trường của runtime-api.',
            })}\n\n`,
          );
          res.end();
          return;
        }
        next(new HttpError(503, 'Chưa cấu hình GEMINI_API_KEY trong môi trường runtime-api.'));
        return;
      }

      if (wantsStream) {
        res.setHeader('Content-Type', 'text/event-stream; charset=utf-8');
        res.setHeader('Cache-Control', 'no-cache');
        res.setHeader('Connection', 'keep-alive');

        for await (const ev of runtimeManager.streamChat({
          workspaceId: req.params.workspaceId,
          userId,
          sessionId: body.sessionId,
          message: body.message,
          roles,
          useDraft: body.useDraft,
        })) {
          res.write(`data: ${JSON.stringify(ev)}\n\n`);
        }
        res.end();
        return;
      }

      const chunks: string[] = [];
      let guardrailReason: string | undefined;
      let streamError: string | undefined;

      for await (const ev of runtimeManager.streamChat({
        workspaceId: req.params.workspaceId,
        userId,
        sessionId: body.sessionId,
        message: body.message,
        roles,
        useDraft: body.useDraft,
      })) {
        if (ev.type === 'chunk') chunks.push(ev.text);
        if (ev.type === 'guardrail') guardrailReason = ev.reason;
        if (ev.type === 'error') streamError = ev.message;
      }

      if (streamError) {
        next(new HttpError(500, streamError));
        return;
      }
      if (guardrailReason) {
        res.status(400).json({ blocked: true, reason: guardrailReason });
        return;
      }

      res.json({
        workspaceId: req.params.workspaceId,
        sessionId: body.sessionId,
        reply: chunks.join('\n'),
      });
    } catch (err) {
      next(err);
    }
  });

  return router;
}
