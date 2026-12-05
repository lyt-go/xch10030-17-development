<template>
  <section class="page" data-module="test_import">
    <header class="page-head">
      <div>
        <h2>检测导入</h2>
        <p class="page-desc">
          按设备和试样核对电子检测结果并开检测导入回执；仅检测时有适用校准凭据且部位正确的读数可正式采用，
          其余保存为待复核。撤回误传只影响之后的采用，外部按原号重交签章后可恢复正确读数，结论仍由材料分析正式选择。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="refresh" type="button" @click="reloadAll">刷新数据</button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">报告包</span>
        <strong class="stat-value">{{ packages.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">可采用读数</span>
        <strong class="stat-value">{{ countByStatus('可采用') }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">待复核读数</span>
        <strong class="stat-value">{{ countByStatus('待复核') }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已选为结论</span>
        <strong class="stat-value">{{ countByStatus('已选为结论') }}</strong>
      </article>
    </div>

    <div class="tab-bar">
      <button
        v-for="tab in tabs"
        :key="tab.key"
        class="tab-btn"
        :class="{ active: activeTab === tab.key }"
        :data-testid="`tab-${tab.key}`"
        type="button"
        @click="activeTab = tab.key"
      >
        {{ tab.label }}
      </button>
    </div>

    <p v-if="message" class="page-message" :class="messageKind">{{ message }}</p>

    <!-- ── 导入登记 ─────────────────────────────────────────────── -->
    <div v-if="activeTab === 'import'" class="panel">
      <h3>导入电子检测结果</h3>
      <form class="import-form" @submit.prevent="submitImport">
        <div class="form-grid">
          <label><span>报告编号 *</span><input v-model="importForm.报告编号" data-testid="imp-报告编号" required /></label>
          <label><span>实验室名称</span><input v-model="importForm.实验室名称" data-testid="imp-实验室名称" /></label>
          <label><span>样品编号 *</span><input v-model="importForm.样品编号" data-testid="imp-样品编号" required /></label>
          <label><span>样品名称 *</span><input v-model="importForm.样品名称" data-testid="imp-样品名称" required /></label>
          <label><span>外部接收单号</span><input v-model="importForm.外部接收单号" data-testid="imp-接收单" placeholder="外部校验人员签回的完整接收单" /></label>
          <label><span>操作人</span><input v-model="importForm.操作人" data-testid="imp-操作人" /></label>
        </div>
        <label class="attach-check">
          <input v-model="importForm.附件异常" type="checkbox" data-testid="imp-附件异常" />
          本次附件存在误传（错标部位等）
        </label>

        <div class="table-scroll"><table class="data-table">
          <thead>
            <tr>
              <th>读数编号 *</th><th>检测设备 *</th><th>检测时间 *</th>
              <th>检测部位</th><th>部位标记</th><th>读数结果</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, index) in importForm.readings" :key="index">
              <td><input v-model="row.读数编号" data-testid="rd-编号" required /></td>
              <td>
                <select v-model="row.检测设备" data-testid="rd-设备" required>
                  <option value="" disabled>请选择设备</option>
                  <option v-for="calib in calibOptions" :key="calib.id" :value="calib.设备名称">
                    {{ calib.设备名称 }}（{{ calib.status === '合格' ? `校准有效至${calib.有效期至}` : `校准${calib.status}` }}）
                  </option>
                </select>
              </td>
              <td><input v-model="row.检测时间" data-testid="rd-时间" placeholder="2026-09-20 09:00" required /></td>
              <td><input v-model="row.检测部位" data-testid="rd-部位" /></td>
              <td>
                <select v-model="row.部位标记正确" data-testid="rd-部位正确">
                  <option :value="true">正确</option>
                  <option :value="false">错标</option>
                </select>
              </td>
              <td><input v-model="row.读数结果" data-testid="rd-结果" /></td>
              <td><button class="link" type="button" @click="importForm.readings.splice(index, 1)">删除</button></td>
            </tr>
          </tbody>
        </table></div>
        <div class="page-actions">
          <button class="btn" data-testid="add-reading" type="button" @click="addReadingRow">新增读数行</button>
          <button class="btn primary" data-testid="submit-import" type="submit">核对并导入</button>
        </div>
      </form>

      <div v-if="lastReceipt" class="receipt-box" data-testid="import-receipt">
        <h4>检测导入回执 {{ lastReceipt.回执编号 }}</h4>
        <p class="receipt-summary">
          报告 {{ lastReceipt.报告编号 }} ｜ 正式采用 {{ lastReceipt.正式采用数 }} 条 ｜
          待复核 {{ lastReceipt.待复核数 }} 条 ｜ 重复跳过 {{ lastReceipt.重复跳过数 }} 条 ｜
          可核销读数 {{ lastReceipt.可核销读数计数 }} 条
        </p>
        <div class="table-scroll"><table class="data-table">
          <thead><tr><th>读数</th><th>判定</th><th>设备</th><th>部位</th><th>回执记载校准出处</th></tr></thead>
          <tbody>
            <tr v-for="(d, i) in lastReceipt.读数明细" :key="i">
              <td>{{ d.读数编号 }}</td>
              <td><span class="badge" :class="decisionClass(d.判定)">{{ d.判定 }}</span></td>
              <td>{{ d.设备 }}</td>
              <td>{{ d.部位正确 ? '正确' : '错标' }}</td>
              <td>{{ d.校准出处 }}</td>
            </tr>
          </tbody>
        </table></div>
      </div>
    </div>

    <!-- ── 报告包与读数（选择检测结果入口） ─────────────────────── -->
    <div v-if="activeTab === 'packages'" class="panel">
      <h3>报告包</h3>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr><th>报告编号</th><th>样品</th><th>当前状态</th><th>导入批次</th><th>重投批次/签章</th><th>外部接收单</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="pkg in packages" :key="pkg.id" data-testid="pkg-row">
            <td>{{ pkg.报告编号 }}</td>
            <td>{{ pkg.样品名称 }}（{{ pkg.样品编号 }}）</td>
            <td><span class="badge" :class="packageClass(pkg.当前状态)">{{ pkg.当前状态 }}</span></td>
            <td>{{ pkg.导入批次号 }}</td>
            <td>{{ pkg.重投批次号 || '—' }}<template v-if="pkg.原包重投号"> / {{ pkg.原包重投号 }}</template></td>
            <td>{{ pkg.接收单号 || '—' }}</td>
            <td class="row-actions">
              <button class="link" type="button" @click="openHistory(pkg.报告编号)">出处回查</button>
              <button
                v-if="pkg.当前状态 !== '已撤回'"
                class="link danger"
                data-testid="withdraw-btn"
                type="button"
                @click="doWithdraw(pkg.报告编号)"
              >撤回误传</button>
              <button
                v-if="pkg.当前状态 === '已撤回'"
                class="link"
                data-testid="resubmit-btn"
                type="button"
                @click="doResubmit(pkg.报告编号)"
              >原号重交签章</button>
            </td>
          </tr>
        </tbody>
      </table></div>

      <h3>选择检测结果（读数池）</h3>
      <p class="page-desc">外部验真确认可接续正确读数；只有可采用读数能由材料分析正式选为成分结论依据。</p>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr>
            <th>读数编号</th><th>来源报告</th><th>设备</th><th>部位</th><th>结果</th>
            <th>状态</th><th>校准出处</th><th>外部验真</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="rd in readings" :key="rd.id" data-testid="reading-row">
            <td>{{ rd.读数编号 }}</td>
            <td>{{ rd.报告编号 }}</td>
            <td>{{ rd.检测设备 }}</td>
            <td>
              {{ rd.检测部位 }}
              <span v-if="!rd.部位标记正确" class="badge warn">错标</span>
            </td>
            <td>{{ rd.读数结果 }}</td>
            <td><span class="badge" :class="readingClass(rd.读数状态)">{{ rd.读数状态 }}</span></td>
            <td class="cell-narrow">{{ rd.校准出处 || '无适用校准' }}</td>
            <td>{{ verifyStatusOf(rd) }}</td>
            <td class="row-actions">
              <button class="link" type="button" @click="openProvenance(rd.id)">出处</button>
              <button
                v-if="rd.读数状态 !== '已选为结论' && rd.读数状态 !== '撤回失效'"
                class="link"
                type="button"
                @click="doOpenVerify(rd)"
              >接续验真</button>
              <button
                v-if="canConfirmVerify(rd)"
                class="link"
                type="button"
                @click="doConfirmVerify(rd)"
              >验真确认</button>
              <button
                v-if="rd.可采用 && rd.读数状态 === '可采用'"
                class="link primary-link"
                data-testid="select-result-btn"
                type="button"
                @click="doSelect(rd)"
              >选为结论</button>
            </td>
          </tr>
        </tbody>
      </table></div>
    </div>

    <!-- ── 回执与校准出处 ──────────────────────────────────────── -->
    <div v-if="activeTab === 'receipts'" class="panel">
      <h3>检测导入回执</h3>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr><th>回执编号</th><th>报告编号</th><th>类型</th><th>状态</th><th>采用/待复核/重复</th><th>可核销读数</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="rc in receipts" :key="rc.id" data-testid="receipt-row">
            <td>{{ rc.回执编号 }}</td>
            <td>{{ rc.报告编号 }}</td>
            <td>{{ rc.回执类型 }}</td>
            <td><span class="badge" :class="receiptClass(rc.当前状态)">{{ rc.当前状态 }}</span></td>
            <td>{{ rc.正式采用数 }} / {{ rc.待复核数 }} / {{ rc.重复跳过数 }}</td>
            <td>{{ rc.可核销读数计数 }}</td>
            <td class="row-actions">
              <button class="link" type="button" @click="openCalibration(rc.回执编号)">查校准出处</button>
            </td>
          </tr>
        </tbody>
      </table></div>
    </div>

    <!-- ── 外部验真 ───────────────────────────────────────────── -->
    <div v-if="activeTab === 'verify'" class="panel">
      <h3>外部验真</h3>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr><th>验真单号</th><th>原报告</th><th>类型</th><th>读数</th><th>状态</th><th>签章</th><th>结论说明</th></tr>
        </thead>
        <tbody>
          <tr v-for="vf in verifications" :key="vf.id" data-testid="verify-row">
            <td>{{ vf.验真单号 }}</td>
            <td>{{ vf.原报告编号 }}</td>
            <td>{{ vf.验真类型 }}</td>
            <td>{{ vf.读数编号 || '整包' }}</td>
            <td><span class="badge" :class="verifyClass(vf.验真状态)">{{ vf.验真状态 }}</span></td>
            <td>{{ vf.签章编号 || '—' }}</td>
            <td>{{ vf.结论说明 }}</td>
          </tr>
        </tbody>
      </table></div>
    </div>

    <!-- ── 出处回查弹窗 ───────────────────────────────────────── -->
    <div v-if="drawer" class="modal-backdrop" data-testid="provenance-modal" @click.self="drawer = null">
      <div class="modal wide">
        <h3>{{ drawer.title }}</h3>
        <pre class="json-box">{{ drawer.body }}</pre>
        <div class="page-actions">
          <button class="btn primary" type="button" @click="drawer = null">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { listEntries } from '@/api/backend-service'
import {
  confirmVerification,
  importPackage,
  listPackages,
  listReadings,
  listReceipts,
  listVerifications,
  openVerification,
  packageHistory,
  readingProvenance,
  receiptCalibration,
  resubmitPackage,
  selectResult,
  withdrawPackage,
  type ImportReading,
} from '@/api/test-import-service'

type Row = Record<string, any>

const tabs = [
  { key: 'import', label: '导入登记' },
  { key: 'packages', label: '报告包与结果选择' },
  { key: 'receipts', label: '回执与校准出处' },
  { key: 'verify', label: '外部验真' },
]
const activeTab = ref('import')
const packages = ref<Row[]>([])
const readings = ref<Row[]>([])
const receipts = ref<Row[]>([])
const verifications = ref<Row[]>([])
const calibOptions = ref<Row[]>([])
const analysisOptions = ref<Row[]>([])
const lastReceipt = ref<Row | null>(null)
const message = ref('')
const messageKind = ref('ok')
const drawer = ref<{ title: string; body: string } | null>(null)

function emptyReading(): ImportReading {
  return {
    读数编号: '', 检测设备: '', 检测时间: '', 检测部位: '',
    部位标记正确: true, 读数结果: '', 备注说明: '',
  }
}

const importForm = ref<{
  报告编号: string; 实验室名称: string; 样品编号: string; 样品名称: string
  外部接收单号: string; 操作人: string; 附件异常: boolean; readings: ImportReading[]
}>({
  报告编号: '', 实验室名称: '', 样品编号: '', 样品名称: '',
  外部接收单号: '', 操作人: '', 附件异常: false,
  readings: [emptyReading()],
})

function addReadingRow() {
  importForm.value.readings.push(emptyReading())
}

function flash(text: string, ok = true) {
  message.value = text
  messageKind.value = ok ? 'ok' : 'err'
}

function countByStatus(status: string) {
  return readings.value.filter((row) => row.读数状态 === status).length
}

async function reloadAll() {
  const [pkg, rd, rc, vf, calibs, analysis] = await Promise.all([
    listPackages(), listReadings(), listReceipts(), listVerifications(),
    listEntries('equipment_calib'), listEntries('material_analysis'),
  ])
  packages.value = (pkg.items as Row[]) ?? []
  readings.value = (rd.items as Row[]) ?? []
  receipts.value = (rc.items as Row[]) ?? []
  verifications.value = (vf.items as Row[]) ?? []
  calibOptions.value = calibs.items
  analysisOptions.value = analysis.items
}

async function submitImport() {
  try {
    const result = await importPackage({
      报告编号: importForm.value.报告编号,
      实验室名称: importForm.value.实验室名称,
      样品编号: importForm.value.样品编号,
      样品名称: importForm.value.样品名称,
      外部接收单号: importForm.value.外部接收单号,
      操作人: importForm.value.操作人,
      附件异常: importForm.value.附件异常,
      readings: importForm.value.readings,
    }) as Row
    flash(String(result.message), Boolean(result.ok))
    if (result.ok) {
      lastReceipt.value = result.receipt as Row
      importForm.value.readings = [emptyReading()]
      await reloadAll()
    }
  } catch (error) {
    flash(error instanceof Error ? error.message : '导入失败', false)
  }
}

async function doWithdraw(reportNo: string) {
  const reason = window.prompt(`撤回报告 ${reportNo} 的原因（只影响之后的采用）`)
  if (!reason) return
  const result = (await withdrawPackage(reportNo, reason)) as Row
  flash(String(result.message), Boolean(result.ok))
  await reloadAll()
}

async function doResubmit(reportNo: string) {
  const seal = window.prompt(`外部按原号 ${reportNo} 重交，请输入签章编号`)
  if (!seal) return
  const result = (await resubmitPackage(reportNo, seal)) as Row
  flash(String(result.message), Boolean(result.ok))
  await reloadAll()
}

function verifyStatusOf(rd: Row) {
  const found = verifications.value.find(
    (v) => v.原报告编号 === rd.报告编号 && v.读数编号 === rd.读数编号,
  )
  return found ? found.验真状态 : '—'
}

function pendingVerifyOf(rd: Row) {
  return verifications.value.find(
    (v) => v.原报告编号 === rd.报告编号
      && v.读数编号 === rd.读数编号
      && v.验真状态 !== '已确认',
  )
}

function canConfirmVerify(rd: Row) {
  return Boolean(pendingVerifyOf(rd))
}

async function doOpenVerify(rd: Row) {
  const result = (await openVerification(rd.报告编号, rd.读数编号)) as Row
  flash(String(result.message), Boolean(result.ok))
  await reloadAll()
}

async function doConfirmVerify(rd: Row) {
  const record = pendingVerifyOf(rd)
  const seal = window.prompt(`确认读数 ${rd.读数编号} 的外部验真签章编号`)
  if (!seal || !record) return
  const result = (await confirmVerification(Number(record.id), seal)) as Row
  flash(String(result.message), Boolean(result.ok))
  await reloadAll()
}

async function doSelect(rd: Row) {
  const options = analysisOptions.value
    .map((a) => `#${a.id} ${a.分析样品} ${a.分析方法}（${a.status}）`)
    .join('\n')
  const answer = window.prompt(`输入要绑定的分析报告 ID：\n${options}`)
  const analysisId = Number(answer)
  if (!analysisId) return
  const result = (await selectResult(Number(rd.id), analysisId)) as Row
  flash(String(result.message), Boolean(result.ok))
  await reloadAll()
}

async function openHistory(reportNo: string) {
  const data = (await packageHistory(reportNo)) as Row
  drawer.value = { title: `报告 ${reportNo} 出处链（原出包/回执/外部验真）`, body: JSON.stringify(data, null, 2) }
}

async function openProvenance(readingId: number) {
  const data = (await readingProvenance(readingId)) as Row
  drawer.value = { title: `读数 #${readingId} 完整出处`, body: JSON.stringify(data, null, 2) }
}

async function openCalibration(receiptNo: string) {
  const data = (await receiptCalibration(receiptNo)) as Row
  drawer.value = { title: `回执 ${receiptNo} 真实采用的校准出处`, body: JSON.stringify(data, null, 2) }
}

const badgeBase: Record<string, string> = {
  可采用: 'ok', 已选为结论: 'ok', 已导入: 'ok', 已确认: 'ok', 已重交: 'info',
  待复核: 'warn', 撤回失效: 'danger', 已撤回: 'danger', 验真中: 'warn', 已接收: 'info',
  重交待确认: 'warn',
}
function readingClass(s: string) { return badgeBase[s] ?? 'info' }
function packageClass(s: string) { return badgeBase[s] ?? 'info' }
function receiptClass(s: string) { return badgeBase[s] ?? 'info' }
function verifyClass(s: string) { return badgeBase[s] ?? 'info' }
function decisionClass(s: string) {
  if (s === '正式采用' || s === '恢复可采用') return 'ok'
  if (s === '重复跳过') return 'info'
  return s === '结论保留' ? 'ok' : 'warn'
}

onMounted(reloadAll)
</script>

<style scoped>
.tab-bar { display: flex; gap: 8px; margin-bottom: 12px; }
.tab-btn { border: 1px solid var(--border); background: #fff; border-radius: 6px; padding: 6px 14px; cursor: pointer; font-size: 13px; }
.tab-btn.active { background: var(--brand); color: #fff; border-color: var(--brand); }
.panel { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 14px; margin-bottom: 16px; }
.panel h3 { margin: 4px 0 12px; font-size: 15px; }
.import-form .form-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 10px; }
.import-form label span { display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px; }
.import-form input, .import-form select { width: 100%; border: 1px solid var(--border); border-radius: 6px; padding: 7px; font-size: 13px; }
.attach-check { display: flex; align-items: center; gap: 6px; font-size: 13px; margin-bottom: 12px; }
.data-table input, .data-table select { width: 100%; border: 1px solid var(--border); border-radius: 4px; padding: 5px; font-size: 12px; }
.page-actions { display: flex; gap: 8px; margin-top: 12px; }
.page-message { padding: 8px 12px; border-radius: 6px; font-size: 13px; }
.page-message.ok { background: #ecfdf3; color: #027a48; border: 1px solid #abefc6; }
.page-message.err { background: #fef3f2; color: #b42318; border: 1px solid #fecdca; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 10px; font-size: 12px; white-space: nowrap; }
.badge.ok { background: #ecfdf3; color: #027a48; }
.badge.warn { background: #fffaeb; color: #b54708; }
.badge.danger { background: #fef3f2; color: #b42318; }
.badge.info { background: #eff8ff; color: #175cd3; }
.link.danger { color: #b42318; }
.link.primary-link { font-weight: 600; }
.cell-narrow { max-width: 260px; font-size: 12px; color: var(--muted); }
.receipt-box { margin-top: 16px; border: 1px solid var(--border); border-radius: 8px; padding: 12px; background: #fafbfc; }
.receipt-summary { font-size: 13px; color: var(--muted); }
.modal.wide { width: min(860px, 100%); }
.json-box { background: #101828; color: #e5e7eb; border-radius: 8px; padding: 14px; font-size: 12px; max-height: 60vh; overflow: auto; }
</style>
