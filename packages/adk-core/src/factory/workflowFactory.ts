import {
  createEvent,
  LlmAgent,
  node,
  NodeContext,
  type RunnableNode,
  Workflow,
} from '@google/adk';
import type { WorkspaceConfig } from '../schemas/workspace.js';
import { buildAgentFromConfig, type PlatformRegistries } from './agentFactory.js';

/**
 * Biên dịch toàn bộ WorkspaceConfig (Agents + Workflow) thành RunnableNode gốc
 * sẵn sàng truyền trực tiếp vào ADK Runner (`agent: rootRunnable`).
 */
export function buildRootRunnable(
  workspaceConfig: WorkspaceConfig,
  registries: PlatformRegistries,
): RunnableNode {
  const agentMap = new Map<string, LlmAgent>();
  for (const agentDef of workspaceConfig.agents) {
    if (agentMap.has(agentDef.id)) {
      throw new Error(`Trùng lặp agent id "${agentDef.id}" trong workspace.`);
    }
    agentMap.set(agentDef.id, buildAgentFromConfig(agentDef, workspaceConfig, registries));
  }

  const wf = workspaceConfig.workflow;
  if (wf.mode === 'single_agent') {
    const entry = agentMap.get(wf.entryAgentId);
    if (!entry) {
      throw new Error(`Không tìm thấy entryAgentId "${wf.entryAgentId}" trong danh sách agents.`);
    }
    return entry;
  }

  // routing_graph mode (ADK 2.0 Graph Workflow)
  const classifierId = wf.classifierAgentId || wf.entryAgentId;
  const classifier = agentMap.get(classifierId);
  if (!classifier) {
    throw new Error(`Không tìm thấy classifierAgentId "${classifierId}" cho routing_graph.`);
  }

  const routeEntries = Object.entries(wf.routes);
  if (routeEntries.length === 0) {
    throw new Error('Workflow routing_graph yêu cầu ít nhất 1 cặp route -> agentId.');
  }

  const routeTargets: Record<string, LlmAgent> = {};
  const usedRouteKeys = new Set<string>();
  for (const [routeKey, targetAgentId] of routeEntries) {
    const normalizedKey = routeKey.trim().toUpperCase();
    const target = agentMap.get(targetAgentId);
    if (!target) {
      throw new Error(`Route "${routeKey}" trỏ tới agent "${targetAgentId}" không tồn tại.`);
    }
    if (target.name === classifier.name) {
      throw new Error(`Target agent "${target.name}" không được trùng với classifier.`);
    }
    routeTargets[normalizedKey] = target;
    usedRouteKeys.add(normalizedKey);
  }

  const fallbackRouteKey =
    wf.defaultAgentId && Object.entries(wf.routes).find(([, aid]) => aid === wf.defaultAgentId)?.[0]?.trim().toUpperCase()
      || Array.from(usedRouteKeys)[0];

  const routerNode = node(
    (_ctx: NodeContext, rawLabel: unknown) => {
      const label = String(rawLabel ?? '').trim().toUpperCase();
      const matched = usedRouteKeys.has(label) ? label : fallbackRouteKey;
      return createEvent({ route: matched });
    },
    { name: `${wf.name}_router` },
  );

  return new Workflow({
    name: wf.name,
    edges: [
      ['START', classifier, routerNode],
      [routerNode, routeTargets],
    ],
  });
}
