import { request } from './client'

// 检测导入工作流接口封装：导入/撤回/原号重交/外部验真/选择结果/出处回查。

export type ImportReading = {
  读数编号: string
  检测设备: string
  检测时间: string
  检测部位: string
  部位标记正确: boolean
  读数结果: string
  备注说明?: string
}

export type ImportPayload = {
  报告编号: string
  实验室名称?: string
  样品编号: string
  样品名称?: string
  外部接收单号?: string
  外部机构?: string
  操作人?: string
  附件异常?: boolean
  备注说明?: string
  readings: ImportReading[]
}

async function post(path: string, body: unknown): Promise<Record<string, unknown>> {
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify(body),
  })
  return await response.json()
}

async function get(path: string): Promise<Record<string, unknown>> {
  const response = await request(path)
  if (!response.ok) throw new Error('检测导入数据读取失败')
  return await response.json()
}

export function listPackages(status?: string) {
  return get(`/api/test-import/packages${status ? `?status=${encodeURIComponent(status)}` : ''}`)
}

export function listReadings(reportNo?: string, status?: string) {
  const params = new URLSearchParams()
  if (reportNo) params.set('report_no', reportNo)
  if (status) params.set('status', status)
  const query = params.toString()
  return get(`/api/test-import/readings${query ? `?${query}` : ''}`)
}

export function listReceipts(reportNo?: string) {
  const query = reportNo ? `?report_no=${encodeURIComponent(reportNo)}` : ''
  return get(`/api/test-import/receipts${query}`)
}

export function listVerifications(status?: string) {
  const query = status ? `?status=${encodeURIComponent(status)}` : ''
  return get(`/api/test-import/verifications${query}`)
}

export function packageHistory(reportNo: string) {
  return get(`/api/test-import/packages/${encodeURIComponent(reportNo)}/history`)
}

export function importPackage(payload: ImportPayload) {
  return post('/api/test-import/import', payload)
}

export function withdrawPackage(报告编号: string, 撤回原因: string, 操作人?: string) {
  return post('/api/test-import/withdraw', { 报告编号, 撤回原因, 操作人 })
}

export function resubmitPackage(报告编号: string, 签章编号: string, 操作人?: string) {
  return post('/api/test-import/resubmit', { 报告编号, 签章编号, 操作人 })
}

export function openVerification(报告编号: string, 读数编号: string) {
  return post('/api/test-import/verifications/open', { 报告编号, 读数编号 })
}

export function confirmVerification(verifyId: number, 签章编号: string) {
  return post(`/api/test-import/verifications/${verifyId}/confirm`, { 签章编号 })
}

export function selectResult(readingId: number, analysisId: number) {
  return post('/api/test-import/select-result', { reading_id: readingId, analysis_id: analysisId })
}

export function readingProvenance(readingId: number) {
  return get(`/api/test-import/readings/${readingId}/provenance`)
}

export function analysisProvenance(analysisId: number) {
  return get(`/api/test-import/analysis/${analysisId}/provenance`)
}

export function receiptCalibration(receiptNo: string) {
  return get(`/api/test-import/receipts/${encodeURIComponent(receiptNo)}/calibration`)
}
