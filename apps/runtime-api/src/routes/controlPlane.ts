import { Router } from 'express';
import {
  ALLOWED_MODELS,
  buildRootRunnable,
  WorkspaceConfigSchema,
  WorkspaceCreateInputSchema,
  type PlatformRegistries,
  type WorkspaceRuntimeManager,
  type WorkspaceStore,
} from '@platform/adk-core';
import { McpConnectorManifestSchema, validateMcpEndpoint } from '@platform/mcp-connectors';
import { HttpError } from '../middleware/errorHandler.js';

export function createControlPlaneRouter(deps: {
  store: WorkspaceStore;
  registries: PlatformRegistries;
  runtimeManager: WorkspaceRuntimeManager;
}): Router {
  const router = Router();
  const { store, registries, runtimeManager } = deps;

  router.get('/registries', (_req, res) => {
    res.json({
      models: ALLOWED_MODELS,
      tools: registries.tools.listMetadata(),
      callbacks: registries.callbacks.listMetadata(),
    });
  });

  router.get('/workspaces', async (_req, res, next) => {
    try {
      const items = await store.list();
      res.json({ workspaces: items });
    } catch (err) {
      next(err);
    }
  });

  router.post('/workspaces', async (req, res, next) => {
    try {
      const input = WorkspaceCreateInputSchema.parse(req.body);
      const created = await store.create(input);
      res.status(201).json({ workspace: created });
    } catch (err) {
      if (err instanceof Error && err.message.includes('đã tồn tại')) {
        next(new HttpError(409, err.message));
        return;
      }
      next(err);
    }
  });

  router.get('/workspaces/:id', async (req, res, next) => {
    try {
      const ws = await store.getById(req.params.id);
      if (!ws) {
        next(new HttpError(404, `Không tìm thấy workspace "${req.params.id}".`));
        return;
      }
      res.json({ workspace: ws });
    } catch (err) {
      next(err);
    }
  });

  router.put('/workspaces/:id/draft', async (req, res, next) => {
    try {
      const draft = WorkspaceConfigSchema.parse(req.body);
      const allowLocalDev = process.env.NODE_ENV !== 'production';
      for (const mcp of draft.mcpServers) {
        const parsedMcp = McpConnectorManifestSchema.parse(mcp);
        const check = validateMcpEndpoint(parsedMcp.endpointUrl, { allowLocalDev });
        if (!check.valid) {
          next(new HttpError(400, `MCP "${parsedMcp.name}": ${check.reason}`));
          return;
        }
      }

      // Kiểm tra cấu hình biên dịch được trước khi lưu
      buildRootRunnable(draft, registries);

      const updated = await store.updateDraft(req.params.id, draft);
      runtimeManager.invalidate(req.params.id);
      res.json({ workspace: updated });
    } catch (err) {
      if (err instanceof Error && err.message.includes('Không tìm thấy workspace')) {
        next(new HttpError(404, err.message));
        return;
      }
      next(err);
    }
  });

  router.post('/workspaces/:id/publish', async (req, res, next) => {
    try {
      const existing = await store.getById(req.params.id);
      if (!existing) {
        next(new HttpError(404, `Không tìm thấy workspace "${req.params.id}".`));
        return;
      }
      // Fail-fast: biên dịch thử toàn bộ Agent + Graph Workflow từ draft trước khi nâng activeVersion
      buildRootRunnable(existing.draft, registries);
      const published = await store.publish(req.params.id);
      runtimeManager.invalidate(req.params.id);
      res.json({ workspace: published });
    } catch (err) {
      next(err);
    }
  });

  router.delete('/workspaces/:id', async (req, res, next) => {
    try {
      const removed = await store.delete(req.params.id);
      if (!removed) {
        next(new HttpError(404, `Không tìm thấy workspace "${req.params.id}".`));
        return;
      }
      runtimeManager.invalidate(req.params.id);
      res.json({ deleted: true, id: req.params.id });
    } catch (err) {
      next(err);
    }
  });

  return router;
}
