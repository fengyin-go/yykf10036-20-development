import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult, PatrolBoard, PatrolResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

async function postPatrol(path: string, body: unknown): Promise<PatrolResult> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  return await response.json()
}

/** 夜间巡视防控交接：圈定一轮读数批量签发区域派办收条。 */
export function issuePatrolHandoff(readingIds: number[]): Promise<PatrolResult> {
  return postPatrol('/api/patrol/issue', { reading_ids: readingIds })
}

/** 更正读数归属的保管区，收条按实际处置范围重新分派。 */
export function correctReadingScope(readingId: number, zone: string): Promise<PatrolResult> {
  return postPatrol('/api/patrol/correct', { reading_id: readingId, zone })
}

/** 确认前调班：收条改派其他班组。 */
export function reassignReceiptTeam(receiptId: number, team: string): Promise<PatrolResult> {
  return postPatrol('/api/patrol/reassign', { receipt_id: receiptId, team })
}

/** 班组待办看板：收条、真实读数、责任人和仍可处置范围。 */
export async function loadPatrolBoard(team?: string): Promise<PatrolBoard> {
  const query = team ? `?team=${encodeURIComponent(team)}` : ''
  const response = await request(`/api/patrol/board${query}`)
  if (!response.ok) throw new Error('班组待办读取失败')
  return await response.json()
}

/** 按收条确认领取。 */
export function claimPatrolReceipt(receiptId: number, team: string, person: string): Promise<PatrolResult> {
  return postPatrol(`/api/patrol/receipts/${receiptId}/claim`, { team, person })
}

/** 确认实际措施：跨班组提交将被拒绝，确认后回写监测待办。 */
export function confirmPatrolReceipt(
  receiptId: number,
  team: string,
  person: string,
  measure: string,
): Promise<PatrolResult> {
  return postPatrol(`/api/patrol/receipts/${receiptId}/confirm`, { team, person, measure })
}
