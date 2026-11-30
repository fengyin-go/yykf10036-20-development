/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 夜间巡视防控交接：读数、收条与班组待办看板。 */
export type PatrolReading = {
  id: number
  监测区域?: string
  实际处置范围?: string
  温度?: string | number
  湿度?: string | number
  交接状态?: string
  责任班组?: string
  派办编号?: string
  缺失?: boolean
}

export type PatrolReceipt = {
  id: number
  派办编号: string
  处置区域: string
  责任班组: string
  状态: string
  status: string
  风险等级?: string
  防控措施?: string
  领取人?: string
  领取班组?: string
  确认人?: string
  确认班组?: string
  可处置: boolean
  备注说明?: string
  支持读数: PatrolReading[]
}

export type PatrolBoard = {
  ok: boolean
  teams: string[]
  actionable_zones: { receipt_id: number; 处置区域: string; 责任班组: string; 状态: string }[]
  receipts: PatrolReceipt[]
}

export type PatrolResult = {
  ok: boolean
  message: string
  assignment_no?: string
  receipts?: PatrolReceipt[]
  duplicates?: PatrolReading[]
  reading?: PatrolReading
  receipt?: PatrolReceipt
}
