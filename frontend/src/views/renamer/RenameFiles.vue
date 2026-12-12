<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { Document, Film, FolderOpened, Refresh, Search, View } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { renamerApi } from '@/api/renamer'
import { useLogDir } from '@/composables/useLogDir'
import type {
  RenameConflictMode,
  RenameEntryPayload,
  RenameFileItem,
  RenameFileResult,
  RenameLogEntry,
  RenameResultStatus,
  RenameScanResult,
  RenameSeason,
  RenameShow
} from '@/types/renamer'

type SplitFormat = 'season' | 's' | 'cn'

interface SplitConfig {
  counts: string
  format: SplitFormat
  move: boolean
}

interface SplitAssignment {
  counts: number[]
  format: SplitFormat
  move: boolean
}

interface PlanRow {
  key: string
  file: RenameFileItem
  target: string
  edited: boolean
  tags: Array<{ text: string; type: '' | 'success' | 'info' | 'warning' | 'danger' }>
}

interface DesktopBridge {
  api?: {
    pick_directory?: (startDir?: string) => Promise<string | null>
  }
}

const rootPath = ref('')
const scanning = ref(false)
const scan = ref<RenameScanResult | null>(null)

const keepLang = ref(true)
const autoNumber = ref(false)
const conflictMode = ref<RenameConflictMode>('skip')

const selected = reactive<Record<string, boolean>>({})
const edited = reactive<Record<string, string>>({})
const renumberSeasons = reactive<Record<string, boolean>>({})
const splitCfg = reactive<Record<string, SplitConfig>>({})
const appliedSplit = reactive<Record<string, SplitAssignment>>({})

const executing = ref(false)
const progressVisible = ref(false)
const progress = reactive({ done: 0, total: 0, renamed: 0, skipped: 0, failed: 0 })
const abortRequested = ref(false)

const results = ref<RenameFileResult[]>([])
const resultVisible = ref(false)
const rescanning = ref(false)

const logVisible = ref(false)
const logsLoading = ref(false)
const logs = ref<RenameLogEntry[]>([])
const { open: openLogFolder } = useLogDir('rename')

const chunkSize = 20

// ---------------------------------------------------------------- 工具函数

function pad2(value: number): string {
  return String(value).padStart(2, '0')
}

function fileKey(item: RenameFileItem): string {
  return `${item.folder}\u0000${item.name}`
}

function seasonKey(show: RenameShow, season: RenameSeason): string {
  return `${show.path}\u0000${season.folder_name ?? ''}`
}

function splitCfgFor(key: string): SplitConfig {
  if (!splitCfg[key]) {
    splitCfg[key] = { counts: '', format: 'season', move: false }
  }
  return splitCfg[key]
}

function formatSeasonFolder(season: number, format: SplitFormat): string {
  if (format === 's') return `S${pad2(season)}`
  if (format === 'cn') return `第${season}季`
  return `Season ${pad2(season)}`
}

function buildTarget(show: RenameShow, season: RenameSeason, item: RenameFileItem, index: number): string {
  const lang = keepLang.value && item.lang_tag ? `.${item.lang_tag}` : ''
  const split = appliedSplit[seasonKey(show, season)]
  if (split) {
    let offset = 0
    for (let i = 0; i < split.counts.length; i += 1) {
      const count = split.counts[i]
      if (index < offset + count) {
        const episode = index - offset + 1
        return `S${pad2(i + 1)}E${pad2(episode)}${lang}${item.ext}`
      }
      offset += count
    }
  }
  let episode: number | null = item.episode
  if (renumberSeasons[seasonKey(show, season)]) {
    episode = item.renumber
  } else if (episode === null) {
    episode = item.auto_number ?? 1
  }
  return `S${pad2(season.season)}E${pad2(episode ?? 1)}${lang}${item.ext}`
}

function splitMoveTarget(show: RenameShow, season: RenameSeason, index: number): string | undefined {
  const split = appliedSplit[seasonKey(show, season)]
  if (!split || !split.move) return undefined
  let offset = 0
  for (let i = 0; i < split.counts.length; i += 1) {
    const count = split.counts[i]
    if (index < offset + count) {
      return `${show.path}/${formatSeasonFolder(i + 1, split.format)}`
    }
    offset += count
  }
  return undefined
}

function splitLabel(show: RenameShow, season: RenameSeason, index: number): string | null {
  const split = appliedSplit[seasonKey(show, season)]
  if (!split) return null
  let offset = 0
  for (let i = 0; i < split.counts.length; i += 1) {
    const count = split.counts[i]
    if (index < offset + count) {
      return `第 ${i + 1} 季 · E${index - offset + 1}`
    }
    offset += count
  }
  return null
}

function defaultChecked(item: RenameFileItem): boolean {
  if (item.half) return false
  if (item.episode !== null) return item.status !== 'noop'
  return autoNumber.value && item.auto_number !== null
}

// ---------------------------------------------------------------- 选择与编辑

function resetSelection(): void {
  for (const key of Object.keys(selected)) delete selected[key]
  const current = scan.value
  if (!current) return
  for (const show of current.shows) {
    for (const season of show.seasons) {
      for (const item of season.files) {
        selected[fileKey(item)] = defaultChecked(item)
      }
    }
  }
}

function clearEdits(): void {
  for (const key of Object.keys(edited)) delete edited[key]
}

function onOptionChanged(): void {
  clearEdits()
  resetSelection()
}

watch([keepLang, autoNumber], onOptionChanged)

function isChecked(item: RenameFileItem): boolean {
  return selected[fileKey(item)] === true
}

function toggleChecked(item: RenameFileItem): void {
  selected[fileKey(item)] = !isChecked(item)
}

function seasonCheckedCount(_show: RenameShow, season: RenameSeason): number {
  return season.files.filter(item => isChecked(item)).length
}

function seasonAllChecked(_show: RenameShow, season: RenameSeason): boolean {
  return season.files.length > 0 && seasonCheckedCount(_show, season) === season.files.length
}

function seasonIndeterminate(_show: RenameShow, season: RenameSeason): boolean {
  const count = seasonCheckedCount(_show, season)
  return count > 0 && count < season.files.length
}

function onSeasonCheckChange(show: RenameShow, season: RenameSeason, value: unknown): void {
  toggleSeason(show, season, Boolean(value))
}

function onRenumberChange(show: RenameShow, season: RenameSeason, value: unknown): void {
  toggleRenumber(show, season, Boolean(value))
}

function onTargetInput(key: string, value: unknown): void {
  setTarget(key, String(value ?? ''))
}

function toggleSeason(_show: RenameShow, season: RenameSeason, value: boolean): void {
  for (const item of season.files) selected[fileKey(item)] = value
}

// ---------------------------------------------------------------- 拆分季

function appliedSplitFor(show: RenameShow, season: RenameSeason): SplitAssignment | undefined {
  return appliedSplit[seasonKey(show, season)]
}

function applySplit(show: RenameShow, season: RenameSeason): void {
  const cfg = splitCfgFor(seasonKey(show, season))
  const parts = cfg.counts
    .split(/[,，\s]+/)
    .map(part => part.trim())
    .filter(Boolean)
    .map(part => Number(part))
  if (!parts.length || parts.some(part => !Number.isInteger(part) || part <= 0)) {
    ElMessage.warning('请输入合法的每季集数，例如 3,2,1')
    return
  }
  const total = parts.reduce((sum, part) => sum + part, 0)
  if (total !== season.files.length) {
    ElMessage.warning(`每季集数合计（${total}）需等于该文件夹文件数（${season.files.length}）`)
    return
  }
  appliedSplit[seasonKey(show, season)] = { counts: parts, format: cfg.format, move: cfg.move }
  clearEdits()
  ElMessage.success(`已按 ${parts.length} 季拆分预览`)
}

function clearSplit(show: RenameShow, season: RenameSeason): void {
  delete appliedSplit[seasonKey(show, season)]
  clearEdits()
}

function toggleRenumber(show: RenameShow, season: RenameSeason, value: boolean): void {
  if (value) delete appliedSplit[seasonKey(show, season)]
  renumberSeasons[seasonKey(show, season)] = value
  clearEdits()
}

// ---------------------------------------------------------------- 扫描

async function pickFolder(): Promise<void> {
  const bridge = (window as unknown as { pywebview?: DesktopBridge }).pywebview
  if (!bridge?.api?.pick_directory) {
    ElMessage.warning('目录快速选择仅在桌面版可用，请手动输入文件夹路径')
    return
  }
  const picked = await bridge.api.pick_directory(rootPath.value.trim() || undefined)
  if (picked) {
    rootPath.value = picked
    void runScan()
  }
}

async function runScan(): Promise<void> {
  const path = rootPath.value.trim()
  if (!path) {
    ElMessage.warning('请输入文件夹路径')
    return
  }
  scanning.value = true
  try {
    const res = await renamerApi.scan(path)
    scan.value = res.data
    for (const key of Object.keys(renumberSeasons)) delete renumberSeasons[key]
    for (const key of Object.keys(appliedSplit)) delete appliedSplit[key]
    for (const key of Object.keys(splitCfg)) delete splitCfg[key]
    clearEdits()
    resetSelection()
  } finally {
    scanning.value = false
  }
}

/** 重命名完成后静默重扫，刷新磁盘上的最新文件名。 */
async function rescanSilently(): Promise<void> {
  if (!scan.value) return
  rescanning.value = true
  try {
    const res = await renamerApi.scan(scan.value.root)
    scan.value = res.data
    for (const key of Object.keys(renumberSeasons)) delete renumberSeasons[key]
    for (const key of Object.keys(appliedSplit)) delete appliedSplit[key]
    clearEdits()
    resetSelection()
  } catch {
    /* 失败提示由请求拦截器统一处理 */
  } finally {
    rescanning.value = false
  }
}

// ---------------------------------------------------------------- 预览行

const allRows = computed<Array<{ show: RenameShow; season: RenameSeason; index: number; row: PlanRow }>>(() => {
  const current = scan.value
  if (!current) return []
  const result: Array<{ show: RenameShow; season: RenameSeason; index: number; row: PlanRow }> = []
  for (const show of current.shows) {
    for (const season of show.seasons) {
      season.files.forEach((file, index) => {
        const key = fileKey(file)
        const target = edited[key] ?? buildTarget(show, season, file, index)
        result.push({ show, season, index, row: { key, file, target, edited: edited[key] !== undefined, tags: [] } })
      })
    }
  }
  return result
})

const checkedRows = computed(() => allRows.value.filter(entry => selected[entry.row.key] === true))

const checkedCount = computed(() => checkedRows.value.length)
const totalCount = computed(() => allRows.value.length)

/** 选中行中「目标文件夹 + 目标名」重复的键集合（用于提示与执行前校验）。 */
const duplicateKeys = computed<Set<string>>(() => {
  const seen = new Map<string, number>()
  for (const entry of checkedRows.value) {
    const folder = splitMoveTarget(entry.show, entry.season, entry.index) ?? entry.row.file.folder
    const key = `${folder}\u0000${entry.row.target.toLowerCase()}`
    seen.set(key, (seen.get(key) ?? 0) + 1)
  }
  return new Set(Array.from(seen.entries()).filter(([, count]) => count > 1).map(([key]) => key))
})

function fileTags(show: RenameShow, season: RenameSeason, item: RenameFileItem, index: number): PlanRow['tags'] {
  const tags: PlanRow['tags'] = []
  if (item.half) tags.push({ text: '特殊集数 .5：需手动输入目标名', type: 'danger' })
  if (item.episode === null) {
    tags.push({
      text: item.auto_number === null ? '无法识别集数' : `无法识别 · 自动编号 E${pad2(item.auto_number)}`,
      type: 'danger'
    })
  }
  if (item.lang_tag) tags.push({ text: item.lang_tag, type: 'success' })
  const split = splitLabel(show, season, index)
  if (split) tags.push({ text: `分季 ${split}`, type: '' })
  if (renumberSeasons[seasonKey(show, season)]) tags.push({ text: `从头编号 E${pad2(item.renumber)}`, type: '' })
  if (item.status === 'noop') tags.push({ text: '已是目标名称', type: 'info' })
  if (item.status === 'caseonly') tags.push({ text: '仅大小写调整', type: 'info' })
  if (item.status === 'duplicate' || item.status === 'chain' || item.status === 'exists') {
    tags.push({ text: `目标已存在${item.conflict_with ? `（${item.conflict_with}）` : ''}`, type: 'warning' })
  }
  if (edited[fileKey(item)] !== undefined) tags.push({ text: '已修改', type: 'warning' })
  const folder = splitMoveTarget(show, season, index) ?? item.folder
  const target = edited[fileKey(item)] ?? buildTarget(show, season, item, index)
  if (duplicateKeys.value.has(`${folder}\u0000${target.toLowerCase()}`)) {
    tags.push({ text: '目标重名', type: 'warning' })
  }
  return tags
}

function seasonRows(show: RenameShow, season: RenameSeason): PlanRow[] {
  return season.files.map((file, index) => {
    const key = fileKey(file)
    return {
      key,
      file,
      target: edited[key] ?? buildTarget(show, season, file, index),
      edited: edited[key] !== undefined,
      tags: fileTags(show, season, file, index)
    }
  })
}

function setTarget(key: string, value: string): void {
  edited[key] = value
}

function resetTarget(key: string): void {
  delete edited[key]
}

// ---------------------------------------------------------------- 执行

function validate(): string | null {
  const rows = checkedRows.value
  if (!rows.length) return '请先勾选需要重命名的文件'
  for (const entry of rows) {
    if (entry.row.file.half && edited[entry.row.key] === undefined) {
      return `「${entry.row.file.name}」是 .5 特殊集，请先手动输入目标文件名`
    }
    if (!entry.row.target.trim()) {
      return `「${entry.row.file.name}」的目标文件名为空`
    }
  }
  if (duplicateKeys.value.size > 0) {
    return '存在目标重名的文件，请调整目标名或冲突处理方式'
  }
  return null
}

async function execute(): Promise<void> {
  const message = validate()
  if (message) {
    ElMessage.warning(message)
    return
  }
  if (conflictMode.value === 'overwrite') {
    try {
      await ElMessageBox.confirm(
        '目标文件已存在时将直接覆盖（删除原目标文件），该操作不可撤销，是否继续？',
        '覆盖确认',
        { type: 'warning', confirmButtonText: '继续重命名', cancelButtonText: '取消' }
      )
    } catch {
      return
    }
  }
  const rows = checkedRows.value
  const entries: RenameEntryPayload[] = rows.map(entry => {
    const payload: RenameEntryPayload = {
      folder: entry.row.file.folder,
      name: entry.row.file.name,
      new_name: entry.row.target
    }
    const targetFolder = splitMoveTarget(entry.show, entry.season, entry.index)
    if (targetFolder) payload.target_folder = targetFolder
    return payload
  })

  progress.done = 0
  progress.total = entries.length
  progress.renamed = 0
  progress.skipped = 0
  progress.failed = 0
  results.value = []
  abortRequested.value = false
  executing.value = true
  progressVisible.value = true
  try {
    for (let start = 0; start < entries.length; start += chunkSize) {
      if (abortRequested.value) break
      const chunk = entries.slice(start, start + chunkSize)
      const res = await renamerApi.rename({
        root: scan.value?.root ?? rootPath.value.trim(),
        entries: chunk,
        conflict_mode: conflictMode.value,
        keep_lang: keepLang.value
      })
      results.value.push(...res.data.results)
      for (const item of res.data.results) {
        if (item.status === 'renamed') progress.renamed += 1
        else if (item.status === 'skipped') progress.skipped += 1
        else progress.failed += 1
      }
      progress.done += chunk.length
    }
    resultVisible.value = true
  } finally {
    executing.value = false
    progressVisible.value = false
  }
  const renamed = progress.renamed
  if (renamed > 0) {
    await rescanSilently()
    ElMessage.success(`已重命名 ${renamed} 个文件`)
  }
  void loadLogs()
}

// ---------------------------------------------------------------- 日志

async function loadLogs(): Promise<void> {
  logsLoading.value = true
  try {
    const res = await renamerApi.logs(200)
    logs.value = res.data.logs
  } finally {
    logsLoading.value = false
  }
}

function openLogs(): void {
  logVisible.value = true
  void loadLogs()
}

const resultSummary = computed(() => {
  const groups = { renamed: 0, skipped: 0, failed: 0 }
  for (const item of results.value) groups[item.status] += 1
  return groups
})

const problemResults = computed(() => results.value.filter(item => item.status !== 'renamed'))

function statusText(status: RenameResultStatus): string {
  if (status === 'renamed') return '已重命名'
  if (status === 'skipped') return '已跳过'
  return '失败'
}

/** 状态标签类型 → 标签配色（原型 .ren-chip 的 is-* 变体）。 */
function tagChipClass(type: '' | 'success' | 'warning' | 'danger' | 'info'): string {
  if (type === 'success') return 'is-success'
  if (type === 'warning') return 'is-warn'
  if (type === 'danger') return 'is-danger'
  if (type === 'info') return 'is-brand'
  return 'is-muted'
}
</script>

<template>
  <div class="page renamer-page">
    <div class="page-head">
      <div>
        <h1 class="page-title">批量改名</h1>
        <p class="page-desc">
          扫描本机目录，按剧集 / 季解析集数并批量重命名。先预览目标名，确认后再执行；扫描只读，执行前可逐行修改。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn btn--sm" type="button" @click="openLogs">
          <el-icon :size="14"><View /></el-icon>
          操作日志
        </button>
      </div>
    </div>

    <!-- 选择文件夹 -->
    <section class="panel">
      <div class="panel-head">
        <div class="panel-title">
          选择文件夹
          <span class="panel-sub">支持一级结构（剧集内直接放视频）与二级结构（剧集 + 季文件夹）</span>
        </div>
      </div>
      <div class="ren-path-row">
        <div class="search">
          <el-icon :size="16"><Search /></el-icon>
          <input
            v-model="rootPath"
            class="input"
            placeholder="输入本机文件夹完整路径，例如 D:/Media/某剧"
            @keyup.enter="runScan"
          />
        </div>
        <button class="btn btn--sm" type="button" @click="pickFolder">
          <el-icon :size="14"><FolderOpened /></el-icon>
          浏览…
        </button>
        <button class="btn btn--sm btn--primary" type="button" :disabled="scanning" @click="runScan">
          {{ scanning ? '扫描中…' : '扫描' }}
        </button>
      </div>

      <template v-if="scan">
        <div class="ren-stats">
          <span class="chip chip--sm">{{ scan.stats.shows }} 个剧集</span>
          <span class="chip chip--sm">{{ scan.stats.seasons }} 个季</span>
          <span class="chip chip--sm">{{ scan.stats.files }} 个文件</span>
          <span v-if="scan.stats.unrecognized" class="ren-chip is-danger">{{ scan.stats.unrecognized }} 个无法识别集数</span>
          <span v-if="scan.stats.conflicts" class="ren-chip is-warn">{{ scan.stats.conflicts }} 个目标冲突</span>
          <span v-if="scan.stats.noop" class="ren-chip is-muted">{{ scan.stats.noop }} 个已符合命名</span>
          <span v-if="scan.stats.half_episodes" class="ren-chip is-danger">{{ scan.stats.half_episodes }} 个 .5 特殊集</span>
        </div>
        <div class="ren-scan-note">扫描路径：{{ scan.root }}</div>
        <div v-if="scan.warnings.length" class="ren-warn">
          <ul>
            <li v-for="(warning, index) in scan.warnings" :key="index">{{ warning }}</li>
          </ul>
        </div>
      </template>
    </section>

    <!-- 每个剧集一张卡 -->
    <section v-for="show in scan?.shows ?? []" :key="show.path" class="panel show-card">
      <div class="show-head">
        <div class="l">
          <h3>{{ show.name }}</h3>
          <span v-if="show.level === 2" class="chip chip--sm">二级结构</span>
          <span v-else-if="show.level === 1" class="chip chip--sm chip--accent">一级结构</span>
          <span v-else class="ren-chip is-danger">无法识别结构</span>
          <span class="p" :title="show.path">{{ show.path }}</span>
        </div>
      </div>

      <div v-if="show.warnings.length" class="ren-warn">
        <ul>
          <li v-for="(warning, index) in show.warnings" :key="index">{{ warning }}</li>
        </ul>
      </div>

      <div v-for="season in show.seasons" :key="season.folder_path">
        <div class="season-head">
          <div class="l">
            <span class="s">S{{ String(season.season).padStart(2, '0') }}</span>
            <span v-if="season.season === 0" class="chip chip--sm">特别篇</span>
            <span class="f">{{ season.folder_name ?? '根目录' }}</span>
            <span class="c">{{ season.files.length }} 个文件</span>
          </div>
          <div class="r">
            <label v-if="season.files.length" class="ren-check">
              <button
                class="cb"
                :class="{ 'is-checked': seasonAllChecked(show, season), 'is-mixed': seasonIndeterminate(show, season) }"
                type="button"
                role="checkbox"
                :aria-checked="seasonAllChecked(show, season)"
                @click="onSeasonCheckChange(show, season, !seasonAllChecked(show, season))"
              >
                <el-icon :size="12"><Check /></el-icon>
              </button>
              全选
            </label>
            <label class="ren-switch">
              <button
                class="sw"
                :class="{ 'is-on': renumberSeasons[seasonKey(show, season)] === true }"
                type="button"
                role="switch"
                :aria-checked="renumberSeasons[seasonKey(show, season)] === true"
                @click="onRenumberChange(show, season, !(renumberSeasons[seasonKey(show, season)] === true))"
              />
              从头开始编号
            </label>
          </div>
        </div>

        <div v-if="season.warnings.length" class="ren-warn">
          <ul>
            <li v-for="(warning, index) in season.warnings" :key="index">{{ warning }}</li>
          </ul>
        </div>

        <div v-if="show.level === 1 && season.files.length > 1" class="ren-split">
          <span class="lab">按集数拆分季</span>
          <input
            v-model="splitCfgFor(seasonKey(show, season)).counts"
            class="input"
            placeholder="每季集数，如 3,2,1（合计需等于文件数）"
          />
          <select v-model="splitCfgFor(seasonKey(show, season)).format" class="input sel" aria-label="季文件夹格式">
            <option value="season">Season 01</option>
            <option value="s">S01</option>
            <option value="cn">第1季</option>
          </select>
          <label class="ren-check">
            <button
              class="cb"
              :class="{ 'is-checked': splitCfgFor(seasonKey(show, season)).move === true }"
              type="button"
              role="checkbox"
              :aria-checked="splitCfgFor(seasonKey(show, season)).move === true"
              @click="splitCfgFor(seasonKey(show, season)).move = !splitCfgFor(seasonKey(show, season)).move"
            >
              <el-icon :size="12"><Check /></el-icon>
            </button>
            移动文件到季文件夹
          </label>
          <button class="btn btn--sm" type="button" @click="applySplit(show, season)">应用</button>
          <button
            v-if="appliedSplitFor(show, season)"
            class="btn btn--text"
            type="button"
            @click="clearSplit(show, season)"
          >
            清除拆分
          </button>
        </div>

        <div v-if="appliedSplitFor(show, season)" class="ren-split-hint">
          已拆分为 {{ appliedSplitFor(show, season)?.counts?.length }} 季，目标文件夹：{{
            appliedSplitFor(show, season)?.format === 's'
              ? 'S01 / S02 …'
              : appliedSplitFor(show, season)?.format === 'cn'
                ? '第1季 / 第2季 …'
                : 'Season 01 / Season 02 …'
          }}
        </div>

        <div v-if="season.files.length" class="ren-table-wrap">
          <div class="tbl ren-tbl">
            <div class="tbl-head">
              <div class="cell" />
              <div class="cell">原文件名</div>
              <div class="cell">目标文件名</div>
              <div class="cell">状态</div>
            </div>
            <div
              v-for="row in seasonRows(show, season)"
              :key="row.key"
              class="trow ren-row"
              :class="{ 'is-selected': isChecked(row.file) }"
            >
              <div class="cell">
                <button
                  class="cb"
                  :class="{ 'is-checked': isChecked(row.file) }"
                  type="button"
                  role="checkbox"
                  :aria-checked="isChecked(row.file)"
                  :aria-label="`选择 ${row.file.name}`"
                  @click="toggleChecked(row.file)"
                >
                  <el-icon :size="12"><Check /></el-icon>
                </button>
              </div>
              <div class="cell file-cell">
                <el-icon :size="15"><Film v-if="row.file.kind === 'video'" /><Document v-else /></el-icon>
                <span class="nm" :title="row.file.name">{{ row.file.name }}</span>
              </div>
              <div class="cell target-cell">
                <input
                  class="input"
                  :class="{ 'is-edited': row.edited }"
                  :value="row.target"
                  @input="onTargetInput(row.key, ($event.target as HTMLInputElement).value)"
                />
                <button
                  v-if="row.edited"
                  class="btn btn--icon btn--sm btn--ghost"
                  type="button"
                  title="还原目标名"
                  @click="resetTarget(row.key)"
                >
                  <el-icon :size="13"><Refresh /></el-icon>
                </button>
              </div>
              <div class="cell ren-tags">
                <span
                  v-for="(tag, index) in fileTags(show, season, row.file, season.files.indexOf(row.file))"
                  :key="index"
                  class="ren-chip"
                  :class="tagChipClass(tag.type)"
                >
                  {{ tag.text }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- 批量操作 -->
    <section v-if="totalCount" class="panel">
      <div class="ren-actions">
        <div class="l">
          <span class="cnt">已勾选 <b>{{ checkedCount }}</b> / {{ totalCount }}</span>
          <select v-model="conflictMode" class="input" aria-label="冲突处理方式">
            <option value="skip">冲突时跳过</option>
            <option value="autonum">冲突时自动编号</option>
            <option value="overwrite">冲突时覆盖</option>
          </select>
          <label class="ren-check">
            <button
              class="cb"
              :class="{ 'is-checked': keepLang }"
              type="button"
              role="checkbox"
              :aria-checked="keepLang"
              @click="keepLang = !keepLang"
            >
              <el-icon :size="12"><Check /></el-icon>
            </button>
            保留语言标记
          </label>
          <label class="ren-check">
            <button
              class="cb"
              :class="{ 'is-checked': autoNumber }"
              type="button"
              role="checkbox"
              :aria-checked="autoNumber"
              @click="autoNumber = !autoNumber"
            >
              <el-icon :size="12"><Check /></el-icon>
            </button>
            无法识别集数时自动编号
          </label>
        </div>
        <div class="r">
          <button class="btn btn--sm" type="button" :disabled="rescanning" @click="rescanSilently">
            <el-icon :size="14"><Refresh /></el-icon>
            重新扫描
          </button>
          <button
            class="btn btn--sm btn--primary"
            type="button"
            :disabled="!checkedCount || executing"
            @click="execute"
          >
            {{ executing ? '重命名中…' : '开始重命名' }}
          </button>
        </div>
      </div>
    </section>

    <div v-if="scan && totalCount === 0" class="panel">
      <div class="empty">
        <h4>没有可处理的文件</h4>
        <p>未发现视频 / 字幕文件或季文件夹。请确认路径下是剧集文件夹（一级或二级结构）后重新扫描。</p>
      </div>
    </div>

    <el-dialog
      v-model="progressVisible"
      title="正在重命名"
      width="460px"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
      :show-close="false"
    >
      <div class="ren-progress-box">
        <div class="progress-line">
          <span class="bar">
            <i :style="{ width: `${progress.total ? Math.round((progress.done / progress.total) * 100) : 0}%` }" />
          </span>
          <span class="pct">{{ progress.total ? Math.round((progress.done / progress.total) * 100) : 0 }}%</span>
        </div>
        <div class="ren-progress-meta">
          已处理 {{ progress.done }} / {{ progress.total }} · 成功 {{ progress.renamed }} · 跳过 {{ progress.skipped }} · 失败 {{ progress.failed }}
        </div>
      </div>
      <template #footer>
        <button class="btn btn--sm" type="button" :disabled="abortRequested" @click="abortRequested = true">
          停止后续批次
        </button>
      </template>
    </el-dialog>

    <el-dialog v-model="resultVisible" title="重命名结果" width="660px">
      <div class="ren-result-sum">
        <span>成功 <b class="is-ok">{{ resultSummary.renamed }}</b></span>
        <span>跳过 <b>{{ resultSummary.skipped }}</b></span>
        <span>失败 <b class="is-fail">{{ resultSummary.failed }}</b></span>
      </div>
      <div v-if="problemResults.length" class="tbl ren-result-tbl">
        <div class="tbl-head">
          <div class="cell">原文件名</div>
          <div class="cell">目标文件名</div>
          <div class="cell">状态</div>
          <div class="cell">原因</div>
        </div>
        <div v-for="(row, index) in problemResults" :key="index" class="trow">
          <div class="cell mono">{{ row.name }}</div>
          <div class="cell mono">{{ row.new_name }}</div>
          <div class="cell">
            <span class="ren-chip" :class="row.status === 'skipped' ? 'is-muted' : 'is-danger'">
              {{ statusText(row.status) }}
            </span>
          </div>
          <div class="cell dim">{{ row.reason || row.note || '—' }}</div>
        </div>
      </div>
      <div v-else class="ren-result-sum is-all-ok">全部文件已按目标名称重命名完成。</div>
      <template #footer>
        <button class="btn btn--sm" type="button" @click="resultVisible = false">关闭</button>
        <button
          class="btn btn--sm btn--primary"
          type="button"
          @click="resultVisible = false; rescanSilently()"
        >
          重新扫描
        </button>
      </template>
    </el-dialog>

    <el-drawer v-model="logVisible" title="操作日志" size="520px">
      <div class="ren-log-toolbar">
        <button class="btn btn--sm" type="button" @click="openLogFolder">
          <el-icon :size="14"><FolderOpened /></el-icon>
          打开日志文件夹
        </button>
        <button class="btn btn--sm" type="button" :disabled="logsLoading" @click="loadLogs">
          <el-icon :size="14"><Refresh /></el-icon>
          刷新
        </button>
      </div>
      <div v-if="!logs.length && !logsLoading" class="empty">
        <p>暂无操作日志</p>
      </div>
      <div v-for="(entry, index) in logs" :key="index" class="ren-log-item" :class="`lv-${entry.level}`">
        <div class="h">
          <span>{{ entry.ts }}</span>
          <span class="lv">{{ entry.level }}</span>
        </div>
        <div class="m">{{ entry.message }}</div>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped lang="scss">
// 改名页内容多：整页滚动，卡片不参与收缩（与原型 renamer-page 一致）。
.renamer-page {
  max-width: none;
  padding: 20px 24px 28px;
}

.renamer-page .panel {
  flex: none;
  margin-bottom: 16px;
}

// ---- 路径与扫描摘要 ----
.ren-path-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 20px 16px;
}

.ren-path-row .search {
  flex: 1;
  min-width: 0;
}

.ren-stats {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 0 20px 14px;
}

.ren-scan-note {
  padding: 0 20px 16px;
  color: var(--t4);
  font-size: 12px;
  line-height: 1.7;
}

.ren-warn {
  margin: 0 20px 14px;
  padding: 10px 12px;
  border: 1px solid var(--note-line);
  border-radius: 10px;
  background: var(--note-bg);
  color: var(--note-text);
  font-size: 12px;
  line-height: 1.7;
}

.ren-warn ul {
  margin: 0;
  padding-left: 17px;
}

// ---- 剧集卡 ----
.show-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 20px;
  border-bottom: 1px solid var(--line);
}

.show-head .l {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}

.show-head h3 {
  color: var(--t1);
  font-size: 15px;
  font-weight: 600;
}

.show-head .p {
  overflow: hidden;
  color: var(--t4);
  font-family: var(--mono);
  font-size: 11.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.season-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 11px 20px;
  border-bottom: 1px solid var(--line);
  background: var(--surface-2);
}

.season-head .l {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}

.season-head .s {
  color: var(--brand);
  font-family: var(--mono);
  font-size: 12px;
  font-weight: 600;
}

.season-head .f {
  color: var(--t3);
  font-size: 12px;
}

.season-head .c {
  color: var(--t4);
  font-size: 11.5px;
}

.season-head .r {
  display: flex;
  flex: none;
  align-items: center;
  gap: 12px;
}

.season-head .sw {
  width: 32px;
  height: 18px;
}

.season-head .sw::after {
  top: 3px;
  left: 3px;
  width: 12px;
  height: 12px;
}

.season-head .sw.is-on::after {
  transform: translateX(14px);
}

.ren-split {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 12px 20px;
  border-bottom: 1px solid var(--line);
  background: var(--surface-2);
}

.ren-split .lab {
  color: var(--t3);
  font-size: 12.5px;
}

.ren-split .input {
  width: 210px;
  height: 32px;
}

.ren-split .sel {
  width: 120px;
}

.ren-split-hint {
  padding: 9px 20px;
  border-bottom: 1px solid var(--line);
  color: var(--t3);
  font-size: 12px;
}

// ---- 计划表 ----
.ren-table-wrap {
  overflow-x: auto;
}

.ren-tbl {
  --cols: 34px minmax(180px, 1.2fr) minmax(200px, 1fr) minmax(190px, 1fr);

  min-width: 620px;
}

.ren-tbl .tbl-head,
.ren-tbl .trow {
  padding: 0 20px;
}

.ren-row {
  cursor: pointer;
}

.ren-row.is-selected {
  background: color-mix(in srgb, var(--brand) 9%, transparent);
}

.file-cell {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.file-cell .el-icon {
  flex: none;
  color: var(--t4);
}

.file-cell .nm {
  overflow: hidden;
  color: var(--t1);
  font-size: 12.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.target-cell {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.target-cell .input {
  min-width: 0;
  height: 32px;
  font-family: var(--mono);
  font-size: 12px;
}

.target-cell .input.is-edited {
  border-color: var(--brand-line);
  background: var(--brand-soft-2);
}

.ren-tags {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
}

// ---- 状态标签 ----
.ren-chip {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 8px;
  border-radius: 6px;
  font-size: 11.5px;
  white-space: nowrap;
  background: var(--surface-3);
  color: var(--t3);
}

.ren-chip.is-brand {
  background: var(--brand-soft);
  color: var(--brand);
}

.ren-chip.is-success {
  background: var(--success-bg);
  color: var(--success);
}

.ren-chip.is-warn {
  background: var(--warning-bg);
  color: var(--warning);
}

.ren-chip.is-danger {
  background: var(--danger-bg);
  color: var(--danger);
}

.ren-chip.is-muted {
  background: var(--surface-3);
  color: var(--t3);
}

// ---- 批量操作 ----
.ren-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 14px 20px;
}

.ren-actions .l {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}

.ren-actions .r {
  display: flex;
  align-items: center;
  gap: 10px;
}

.ren-actions .cnt {
  color: var(--t3);
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
}

.ren-actions .cnt b {
  color: var(--t1);
  font-weight: 600;
}

.ren-actions select.input {
  width: 132px;
  height: 32px;
}

.ren-check {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--t3);
  font-size: 12.5px;
  cursor: pointer;
}

.ren-check:hover {
  color: var(--t1);
}

.ren-switch {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--t3);
  font-size: 12px;
  cursor: pointer;
}

// ---- 进度 / 结果 / 日志 ----
.ren-progress-box {
  padding: 4px 0;
}

.ren-progress-meta {
  margin-top: 12px;
  color: var(--t3);
  font-size: 12.5px;
  font-variant-numeric: tabular-nums;
}

.ren-result-sum {
  display: flex;
  gap: 16px;
  padding: 2px 0 14px;
  color: var(--t3);
  font-size: 13px;
}

.ren-result-sum b {
  font-size: 17px;
  font-weight: 600;
}

.ren-result-sum b.is-ok {
  color: var(--success);
}

.ren-result-sum b.is-fail {
  color: var(--danger);
}

.ren-result-sum.is-all-ok {
  padding: 4px 0 12px;
  color: var(--success);
}

.ren-result-tbl {
  --cols: minmax(140px, 1fr) minmax(130px, 1fr) 84px minmax(120px, 1fr);

  overflow: hidden;
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: 10px;
}

.ren-result-tbl .tbl-head,
.ren-result-tbl .trow {
  padding: 0 12px;
}

.ren-result-tbl .cell {
  overflow: hidden;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ren-result-tbl .trow {
  cursor: default;
}

.ren-log-toolbar {
  display: flex;
  gap: 8px;
  margin-bottom: 6px;
}

.ren-log-item {
  padding: 10px 0;
  border-top: 1px solid var(--line);
}

.ren-log-item:first-of-type {
  border-top: 0;
}

.ren-log-item .h {
  display: flex;
  justify-content: space-between;
  color: var(--t4);
  font: 11px/1.6 var(--mono);
}

.ren-log-item .m {
  margin-top: 3px;
  color: var(--t2);
  font-size: 12.5px;
  line-height: 1.6;
}

.ren-log-item.lv-warn .h .lv {
  color: var(--warning);
}

.ren-log-item.lv-error .m {
  color: var(--danger);
}

@media (max-width: 1280px) {
  .renamer-page {
    padding: 18px 18px 24px;
  }
}

@media (max-width: 900px) {
  .ren-tbl .tbl-head,
  .ren-tbl .trow {
    padding: 0 14px;
  }

  .ren-path-row {
    flex-wrap: wrap;
  }

  .ren-path-row .search {
    width: 100%;
  }

  .ren-actions .l {
    width: 100%;
  }

  .tbl.ren-tbl {
    --cols: 30px minmax(160px, 1.1fr) minmax(190px, 0.9fr) 160px;

    min-width: 620px;
  }
}

@media (max-width: 700px) {
  .ren-split {
    gap: 8px;
  }

  .ren-split .input {
    width: 100%;
  }

  .ren-actions .r {
    width: 100%;
    justify-content: flex-end;
  }

  .tbl.ren-tbl {
    --cols: 28px minmax(140px, 1fr) minmax(168px, 0.9fr) 146px;

    min-width: 560px;
  }

  .tbl.ren-result-tbl {
    --cols: minmax(110px, 1fr) 116px 74px minmax(96px, 1fr);

    min-width: 500px;
  }
}
</style>
