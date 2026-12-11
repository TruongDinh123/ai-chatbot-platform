import 'dotenv/config';
import * as path from 'node:path';
import cors from 'cors';
import express, { type Express } from 'express';
import {
  createDefaultCallbackRegistry,
  createDefaultToolRegistry,
  JsonFileWorkspaceStore,
  WorkspaceRuntimeManager,
  type PlatformRegistries,
  type WorkspaceStore,
} from '@platform/adk-core';
import { errorHandler } from './middleware/errorHandler.js';
import { createChatRouter } from './routes/chat.js';
import { createControlPlaneRouter } from './routes/controlPlane.js';

export function createApp(options?: { dataDir?: string }): {
  app: Express;
  store: WorkspaceStore;
  registries: PlatformRegistries;
  runtimeManager: WorkspaceRuntimeManager;
} {
  const dataDir = options?.dataDir ?? path.resolve(process.env.DATA_DIR ?? './data/workspaces');
  const corsOrigins = (process.env.CORS_ORIGINS ?? 'http://localhost:5175')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);

  const store = new JsonFileWorkspaceStore(dataDir);
  const registries: PlatformRegistries = {
    tools: createDefaultToolRegistry(),
    callbacks: createDefaultCallbackRegistry(),
  };
  const runtimeManager = new WorkspaceRuntimeManager(store, registries);

  const app = express();
  app.use(cors({ origin: corsOrigins }));
  app.use(express.json({ limit: '2mb' }));

  app.get('/health', (_req, res) => {
    res.json({
      status: 'ok',
      service: 'ai-chatbot-platform-runtime-api',
      hasGeminiKey: Boolean(process.env.GEMINI_API_KEY || process.env.GOOGLE_API_KEY),
    });
  });

  app.use('/api', createControlPlaneRouter({ store, registries, runtimeManager }));
  app.use('/api', createChatRouter(runtimeManager));
  app.use(errorHandler);

  return { app, store, registries, runtimeManager };
}

const isMain = process.argv[1] && path.resolve(process.argv[1]).endsWith('index.ts')
  || process.argv[1] && path.resolve(process.argv[1]).endsWith('index.js');

if (isMain && !process.env.NO_AUTO_LISTEN) {
  const port = Number(process.env.PORT ?? 4000);
  const { app } = createApp();
  app.listen(port, () => {
    console.log(`[runtime-api] Listening on http://localhost:${port}`);
  });
}
