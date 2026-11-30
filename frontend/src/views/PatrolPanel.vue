<template>
  <section class="patrol-panel" :data-mode="mode" data-testid="patrol-panel">
    <header class="patrol-head">
      <div>
        <h3>夜间巡视防控交接</h3>
        <p v-if="mode === 'issue'" class="page-desc">
          值班员按巡视路线圈定一轮读数，逐条核明影响的保管区后批量签发区域派办收条，交风险防控处理。
        </p>
        <p v-else class="page-desc">
          风险防控按区域派办收条确认领取和实际措施，分区处理结果回写监测待办；跨班组提交措施将被拒绝。
        </p>
      </div>
      <div v-if="mode === 'issue'" class="page-actions">
        <button
          class="btn primary"
          type="button"
          data-testid="issue-handoff"
          :disabled="!selectedIds.length"
          @click="submitIssue"
        >
          签发防控交接（{{ selectedIds.length }}条读数）
        </button>
      </div>
    </header>

    <p v-if="message" class="patrol-message" :class="{ 'error-text': isError }" data-testid="patrol-message">
      {{ message }}
    </p>

    <template v-if="mode === 'issue'">
      <p v-if="lastAssignment" class="patrol-assignment">
        本轮派办编号：<strong data-testid="assignment-no">{{ lastAssignment }}</strong>
      </p>
      <table class="data-table">
        <thead>
          <tr>
            <th>圈定</th>
            <th>编号</th>
            <th>监测区域</th>
            <th>温度</th>
            <th>湿度</th>
            <th>实际处置范围</th>
            <th>责任班组</th>
            <th>派办编号</th>
            <th>交接状态</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in readings" :key="row.id" :data-testid="`patrol-reading-${row.id}`">
            <td>
              <input
                type="checkbox"
                :data-testid="`select-${row.id}`"
                :checked="selectedIds.includes(row.id)"
                :disabled="handoffState(row) === '已确认'"
                @change="toggle(row.id)"
              />
            </td>
            <td>{{ row.id }}</td>
            <td>{{ row['监测区域'] }}</td>
            <td>{{ row['温度'] }}</td>
            <td>{{ row['湿度'] }}</td>
            <td>
              <input
                v-model="corrections[row.id]"
                class="patrol-input"
                :data-testid="`correct-input-${row.id}`"
                placeholder="实际保管区"
              />
            </td>
            <td>{{ row['责任班组'] || '—' }}</td>
            <td>{{ row['派办编号'] || '—' }}</td>
            <td>{{ handoffState(row) }}</td>
            <td class="row-actions">
              <button
                class="link"
                type="button"
                :data-testid="`correct-${row.id}`"
                @click="submitCorrect(row)"
              >
                更正归属
              </button>
            </td>
          </tr>
          <tr v-if="!readings.length">
            <td colspan="10" class="empty-state">暂无监测记录</td>
          </tr>
        </tbody>
      </table>
    </template>

    <template v-else>
      <div class="patrol-toolbar">
        <label>
          <span>当前班组</span>
          <input
            v-model="team"
            list="patrol-teams"
            data-testid="patrol-team"
            placeholder="选择或输入班组"
            @change="reloadBoard"
          />
          <datalist id="patrol-teams">
            <option v-for="item in teams" :key="item" :value="item" />
          </datalist>
        </label>
        <label>
          <span>值班人</span>
          <input v-model="person" data-testid="patrol-person" placeholder="值班人姓名" />
        </label>
        <button class="btn" type="button" data-testid="reload-board" @click="reloadBoard">刷新待办</button>
      </div>
      <p v-if="actionableZones.length" class="patrol-actionable" data-testid="actionable-zones">
        仍可处置范围：
        <span v-for="zone in actionableZones" :key="zone.receipt_id" class="legend-item">
          {{ zone.处置区域 }}（{{ zone.责任班组 }}·{{ zone.状态 }}）
        </span>
      </p>
      <table class="data-table">
        <thead>
          <tr>
            <th>派办编号</th>
            <th>处置区域</th>
            <th>责任班组</th>
            <th>收条状态</th>
            <th>支持读数</th>
            <th>领取</th>
            <th>确认</th>
            <th>实际措施</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="receipt in receipts" :key="receipt.id" :data-testid="`receipt-${receipt.id}`">
            <td>{{ receipt.派办编号 }}</td>
            <td>{{ receipt.处置区域 }}</td>
            <td>{{ receipt.责任班组 }}</td>
            <td>{{ receipt.状态 }}</td>
            <td>
              <ul class="patrol-readings">
                <li v-for="rd in receipt.支持读数" :key="rd.id">
                  #{{ rd.id }} {{ rd.监测区域 }} {{ rd.温度 }}℃/{{ rd.湿度 }}%（{{ rd.交接状态 || '未签发' }}）
                </li>
              </ul>
            </td>
            <td>{{ receipt.领取人 ? `${receipt.领取班组}·${receipt.领取人}` : '—' }}</td>
            <td>{{ receipt.确认人 ? `${receipt.确认班组}·${receipt.确认人}` : '—' }}</td>
            <td>
              <span v-if="receipt.状态 === '已确认'">{{ receipt.防控措施 }}</span>
              <input
                v-else
                v-model="measures[receipt.id]"
                class="patrol-input"
                :data-testid="`measure-${receipt.id}`"
                placeholder="填写实际措施"
              />
            </td>
            <td class="row-actions">
              <button
                v-if="receipt.状态 === '待领取'"
                class="link"
                type="button"
                :data-testid="`claim-${receipt.id}`"
                @click="submitClaim(receipt)"
              >
                领取
              </button>
              <button
                v-if="receipt.状态 === '已领取'"
                class="link"
                type="button"
                :data-testid="`confirm-${receipt.id}`"
                @click="submitConfirm(receipt)"
              >
                确认措施
              </button>
              <template v-if="receipt.可处置">
                <input
                  v-model="reassigns[receipt.id]"
                  class="patrol-input patrol-input-sm"
                  :data-testid="`reassign-input-${receipt.id}`"
                  placeholder="调班至"
                />
                <button
                  class="link"
                  type="button"
                  :data-testid="`reassign-${receipt.id}`"
                  @click="submitReassign(receipt)"
                >
                  调班
                </button>
              </template>
            </td>
          </tr>
          <tr v-if="!receipts.length">
            <td colspan="9" class="empty-state">当前班组暂无区域派办收条</td>
          </tr>
        </tbody>
      </table>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  claimPatrolReceipt,
  confirmPatrolReceipt,
  correctReadingScope,
  issuePatrolHandoff,
  listEntries,
  loadPatrolBoard,
  reassignReceiptTeam,
} from '@/api/backend-service'
import type { EntryRow, PatrolReceipt } from '@/data/types'

const props = defineProps<{ mode: 'issue' | 'handle' }>()
const emit = defineEmits<{ changed: [] }>()

const message = ref('')
const isError = ref(false)

// 签发模式：圈定读数、逐条核明保管区
const readings = ref<EntryRow[]>([])
const selectedIds = ref<number[]>([])
const corrections = ref<Record<number, string>>({})
const lastAssignment = ref('')

// 办理模式：班组待办
const team = ref('')
const person = ref('')
const teams = ref<string[]>([])
const receipts = ref<PatrolReceipt[]>([])
const actionableZones = ref<{ receipt_id: number; 处置区域: string; 责任班组: string; 状态: string }[]>([])
const measures = ref<Record<number, string>>({})
const reassigns = ref<Record<number, string>>({})

function handoffState(row: EntryRow): string {
  return String(row['交接状态'] || '未签发')
}

function toggle(id: number) {
  selectedIds.value = selectedIds.value.includes(id)
    ? selectedIds.value.filter((item) => item !== id)
    : [...selectedIds.value, id]
}

function report(ok: boolean, text: string) {
  message.value = text
  isError.value = !ok
}

async function reloadReadings() {
  const payload = await listEntries('environment', { size: '200' })
  readings.value = payload.items
  const next: Record<number, string> = {}
  for (const row of payload.items) {
    next[row.id] = String(row['实际处置范围'] || row['监测区域'] || '')
  }
  corrections.value = next
}

async function reloadBoard() {
  const payload = await loadPatrolBoard(team.value.trim() || undefined)
  teams.value = payload.teams
  receipts.value = payload.receipts
  actionableZones.value = payload.actionable_zones
}

async function reload() {
  if (props.mode === 'issue') await reloadReadings()
  else await reloadBoard()
}

async function submitIssue() {
  try {
    const result = await issuePatrolHandoff(selectedIds.value)
    report(result.ok, result.message)
    if (result.ok) {
      lastAssignment.value = result.assignment_no || ''
      selectedIds.value = []
      await reloadReadings()
      emit('changed')
    }
  } catch (error) {
    report(false, error instanceof Error ? error.message : '签发失败')
  }
}

async function submitCorrect(row: EntryRow) {
  const zone = (corrections.value[row.id] || '').trim()
  try {
    const result = await correctReadingScope(row.id, zone)
    report(result.ok, result.message)
    if (result.ok) {
      await reloadReadings()
      emit('changed')
    }
  } catch (error) {
    report(false, error instanceof Error ? error.message : '更正失败')
  }
}

async function submitClaim(receipt: PatrolReceipt) {
  try {
    const result = await claimPatrolReceipt(receipt.id, team.value.trim(), person.value.trim())
    report(result.ok, result.message)
    if (result.ok) {
      await reloadBoard()
      emit('changed')
    }
  } catch (error) {
    report(false, error instanceof Error ? error.message : '领取失败')
  }
}

async function submitConfirm(receipt: PatrolReceipt) {
  try {
    const result = await confirmPatrolReceipt(
      receipt.id,
      team.value.trim(),
      person.value.trim(),
      measures.value[receipt.id] || '',
    )
    report(result.ok, result.message)
    if (result.ok) {
      await reloadBoard()
      emit('changed')
    }
  } catch (error) {
    report(false, error instanceof Error ? error.message : '确认失败')
  }
}

async function submitReassign(receipt: PatrolReceipt) {
  try {
    const result = await reassignReceiptTeam(receipt.id, (reassigns.value[receipt.id] || '').trim())
    report(result.ok, result.message)
    if (result.ok) {
      await reloadBoard()
      emit('changed')
    }
  } catch (error) {
    report(false, error instanceof Error ? error.message : '调班失败')
  }
}

onMounted(reload)
</script>
