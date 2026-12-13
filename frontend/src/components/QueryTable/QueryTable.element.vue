<!--
 * @Author: Lumine-YC yyc_it@foxmail.com
 * @Date: 2026-12-02 15:42:35
 * @LastEditors: Lumine-YC yyc_it@foxmail.com
 * @LastEditTime: 2026-12-04 10:50:50
 * @Description: Element Plus 查询表格，组合搜索区、工具栏、表格与分页
-->
<script setup lang="ts" generic="Row extends object">
import {
  ElLoading,
  ElPagination,
  ElTable,
  ElTableColumn,
} from 'element-plus'
import { RefreshLeft, Search } from '@element-plus/icons-vue'
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import type { TableInstance } from 'element-plus'
import SearchFormElement from '../SearchForm/SearchForm.element.vue'
import type {
  QueryTableColumn,
  QueryTableEmits,
  QueryTableExpose,
  QueryTableParams,
  QueryTableProps,
  QueryTableSort,
  SearchField,
  SearchFormValues,
} from './types'

defineOptions({ name: 'QueryTableElement' })

const props = withDefaults(defineProps<QueryTableProps<Row>>(), {
  fields: () => [],
  initialSearch: () => ({}),
  searchColumns: 4,
  labelWidth: 'auto',
  showSearch: true,
  toolbarAlign: 'left',
  rowKey: 'id',
  selectable: false,
  pageSize: 10,
  pageSizes: () => [10, 20, 50, 100],
  showPagination: true,
  emptyText: '暂无数据',
  border: false,
  tree: false,
  childrenKey: 'children',
  defaultExpandAll: true,
  treeIndent: 16,
  fitHeight: false,
  debounce: 300,
})

const emit = defineEmits<QueryTableEmits<Row>>()

/** 本地注册 loading 指令，避免依赖使用方是否全量注册 Element Plus */
const vLoading = ElLoading.directive

const searchValues = ref<SearchFormValues>({ ...props.initialSearch })
/** 已生效的搜索值，只有点击搜索、重置或表头筛选联动时才会更新 */
const appliedSearch = ref<SearchFormValues>({ ...props.initialSearch })
const list = shallowRef<Row[]>([])
const total = ref(0)
const loading = ref(false)
const page = ref(1)
const pageSize = ref(props.pageSize)
const sort = ref<QueryTableSort | undefined>(
  props.defaultSort ? { ...props.defaultSort } : undefined
)
const filters = ref<Record<string, string[]>>({})
const isNarrow = ref(false)
const tableRef = ref<TableInstance | null>(null)
const tableWrapRef = ref<HTMLElement | null>(null)
/** 跟随父容器时的表格高度，未开启 fitHeight 时为 undefined */
const tableHeight = ref<number>()
let tableResizeObserver: ResizeObserver | null = null

/** 窄屏下精简分页布局，避免控件换行溢出；总数由组件外侧的 .qt-total 单独渲染 */
const paginationLayout = computed(() =>
  isNarrow.value ? 'prev, pager, next' : 'sizes, prev, pager, next, jumper',
)

/** 工具栏类名，由 toolbarAlign 控制左右对齐 */
const toolbarClass = computed(() => [
  'query-table__toolbar',
  `query-table__toolbar--${props.toolbarAlign}`,
])

/** 交给 Element Plus 的初始排序，保证表头箭头与内部排序状态一致 */
const tableDefaultSort = computed(() => {
  const initial = props.defaultSort
  if (!initial) return undefined
  const column = props.columns.find((item) => item.key === initial.field)
  return {
    prop: column?.dataIndex ?? column?.key ?? initial.field,
    order: initial.order === 'asc' ? ('ascending' as const) : ('descending' as const),
  }
})

let queryTimer: ReturnType<typeof setTimeout> | null = null
let requestSeq = 0

/** 取消尚未执行的防抖请求 */
function cancelPendingQuery() {
  if (queryTimer === null) return
  clearTimeout(queryTimer)
  queryTimer = null
}

/** 防抖调度查询，搜索、重置、翻页、排序与筛选统一走这里 */
function scheduleQuery() {
  cancelPendingQuery()
  queryTimer = setTimeout(() => {
    queryTimer = null
    void fetchData()
  }, Math.max(0, props.debounce))
}

/** 生成当前最终查询参数的快照，对外事件与 expose 都使用同一份结构 */
function buildParams(): QueryTableParams {
  return {
    page: page.value,
    pageSize: pageSize.value,
    sort: sort.value ? { ...sort.value } : undefined,
    filters: { ...filters.value },
    search: { ...appliedSearch.value },
  }
}

/**
 * 查找列关联的搜索字段。
 *
 * @param column 列配置
 * @returns 关联字段，未配置 filterField 或字段类型不支持同步时返回 undefined
 */
function linkedField(column: QueryTableColumn): SearchField | undefined {
  if (!column.filters || !column.filterField) return undefined
  return props.fields.find(
    (field) =>
      field.name === column.filterField
      && (field.type === 'select' || field.type === 'radio' || field.type === 'checkbox'),
  )
}

/**
 * 把搜索值转换为列筛选状态，未关联的列筛选保持不变。
 *
 * @param values 搜索表单值
 * @returns 新的筛选状态
 */
function filtersFromSearch(values: SearchFormValues): Record<string, string[]> {
  const next = { ...filters.value }
  props.columns.forEach((column) => {
    const field = linkedField(column)
    if (!field) return
    const raw = values[field.name]
    const list = Array.isArray(raw)
      ? raw
      : raw === undefined || raw === ''
        ? []
        : [String(raw)]
    if (list.length === 0) {
      delete next[column.key]
    } else {
      next[column.key] = [...list]
    }
  })
  return next
}

/**
 * 把列筛选状态回写到关联的搜索字段，同时更新表单展示值与已生效值。
 *
 * @param nextFilters 最新筛选状态
 */
function syncSearchFromFilters(nextFilters: Record<string, string[]>) {
  const nextSearch = { ...searchValues.value }
  const nextApplied = { ...appliedSearch.value }
  props.columns.forEach((column) => {
    const field = linkedField(column)
    if (!field) return
    const values = nextFilters[column.key] ?? []
    const value = field.type === 'checkbox'
      ? (values.length > 0 ? [...values] : undefined)
      : values[0]
    nextSearch[field.name] = value
    nextApplied[field.name] = value
  })
  searchValues.value = nextSearch
  appliedSearch.value = nextApplied
}

/** 初始化筛选状态，保证 initialSearch 与表头筛选高亮一致 */
filters.value = filtersFromSearch(props.initialSearch)

/** 调用父组件传入的 query 方法；用序号丢弃过期响应，避免快速切换时数据错乱 */
async function fetchData() {
  const seq = ++requestSeq
  const params = buildParams()
  loading.value = true
  emit('query-change', params)
  try {
    const result = await props.query(params)
    if (seq !== requestSeq) return
    list.value = result.list
    total.value = result.total
    emit('loaded', result)
  } catch (error) {
    if (seq !== requestSeq) return
    list.value = []
    total.value = 0
    emit('error', error)
  } finally {
    if (seq === requestSeq) {
      loading.value = false
    }
  }
}

/** 按表格容器的真实高度设置表格高度，表头固定、表体内部滚动 */
function syncTableHeight() {
  const wrap = tableWrapRef.value
  if (!props.fitHeight || !wrap) {
    tableHeight.value = undefined
    return
  }
  const height = Math.floor(wrap.getBoundingClientRect().height)
  tableHeight.value = height > 0 ? height : undefined
}

/** 监听表格容器尺寸变化，窗口或布局变化时实时更新表格高度 */
function observeTableSize() {
  tableResizeObserver?.disconnect()
  tableResizeObserver = null
  if (!props.fitHeight) {
    syncTableHeight()
    return
  }
  const wrap = tableWrapRef.value
  if (!wrap) return
  tableResizeObserver = new ResizeObserver(syncTableHeight)
  tableResizeObserver.observe(wrap)
  syncTableHeight()
}

watch(
  () => props.fitHeight,
  () => {
    observeTableSize()
  },
)

/**
 * 搜索：记录最新条件并回到第一页。
 *
 * @param values 搜索表单快照
 */
function handleSearch(values: SearchFormValues) {
  searchValues.value = { ...values }
  appliedSearch.value = { ...values }
  filters.value = filtersFromSearch(values)
  page.value = 1
  scheduleQuery()
  emit('search', buildParams())
}

/**
 * 恢复搜索区的默认值（`initialSearch`）与关联的列筛选，回到第一页并清空行选择。
 *
 * 重置是「回到默认值」而不是「清空」：例如任务页默认只看启用任务，
 * 重置后仍应停在「启用任务」这一默认选项上。
 */
function resetSearchState() {
  const defaults: SearchFormValues = { ...props.initialSearch }
  searchValues.value = defaults
  appliedSearch.value = { ...defaults }
  filters.value = filtersFromSearch(defaults)
  page.value = 1
  clearSelection()
}

/** 搜索区重置：回到默认值，保持防抖，避免与搜索按钮的连续操作重复请求 */
function handleSearchReset() {
  resetSearchState()
  scheduleQuery()
  emit('reset', buildParams())
}

/** 排序变化：取消排序时 sort 为 undefined */
function handleSortChange(change: { prop: string | null; order: 'ascending' | 'descending' | null }) {
  if (!change.prop || !change.order) {
    sort.value = undefined
  } else {
    const column = props.columns.find((item) => (item.dataIndex ?? item.key) === change.prop)
    sort.value = {
      field: column?.key ?? change.prop,
      order: change.order === 'ascending' ? 'asc' : 'desc',
    }
  }
  page.value = 1
  scheduleQuery()
  emit('sort-change', buildParams())
}

/**
 * 列筛选变化：Element Plus 只回传当前列，需要与已有筛选状态合并。
 *
 * @param nextFilters 当前列的筛选结果
 */
function handleFilterChange(nextFilters: Record<string, string[]>) {
  const merged = { ...filters.value }
  Object.entries(nextFilters).forEach(([key, values]) => {
    if (values.length === 0) {
      delete merged[key]
    } else {
      merged[key] = [...values]
    }
  })
  filters.value = merged
  syncSearchFromFilters(merged)
  page.value = 1
  scheduleQuery()
  emit('filter-change', buildParams())
}

/**
 * 页码变化。
 *
 * @param nextPage 目标页码
 */
function handlePageChange(nextPage: number) {
  page.value = nextPage
  scheduleQuery()
  emit('page-change', buildParams())
}

/**
 * 每页条数变化，回到第一页。
 *
 * @param nextSize 目标每页条数
 */
function handlePageSizeChange(nextSize: number) {
  pageSize.value = nextSize
  page.value = 1
  scheduleQuery()
  emit('page-change', buildParams())
}

/**
 * 行选择变化，直接向父组件透传当前选中行。
 *
 * @param rows 选中的行数据
 */
function handleSelectionChange(rows: Row[]) {
  emit('selection-change', rows)
}

/** 清空行选择，表格未挂载时不处理 */
function clearSelection() {
  tableRef.value?.clearSelection()
}

/**
 * 获取默认单元格文本。
 *
 * @param column 列配置
 * @param row 行数据
 * @returns 字段值转换后的文本
 */
function cellText(column: QueryTableColumn, row: Row): string {
  const record = row as unknown as Record<string, unknown>
  const value = record[column.dataIndex ?? column.key]
  return value === null || value === undefined ? '' : String(value)
}

/** 使用当前参数立即刷新，并取消尚未执行的防抖请求 */
async function refresh() {
  cancelPendingQuery()
  await fetchData()
}

/** 恢复默认查询条件、回到第一页并立即刷新 */
async function reset() {
  resetSearchState()
  cancelPendingQuery()
  emit('reset', buildParams())
  await fetchData()
}

/**
 * 监听窄屏断点，切换分页布局。
 *
 * @param event matchMedia 结果或变化事件
 */
function handleNarrowChange(event: MediaQueryList | MediaQueryListEvent) {
  isNarrow.value = event.matches
}

let narrowQuery: MediaQueryList | null = null

onMounted(() => {
  narrowQuery = window.matchMedia('(max-width: 768px)')
  handleNarrowChange(narrowQuery)
  narrowQuery.addEventListener('change', handleNarrowChange)
  observeTableSize()
  void fetchData()
})

onBeforeUnmount(() => {
  cancelPendingQuery()
  tableResizeObserver?.disconnect()
  tableResizeObserver = null
  narrowQuery?.removeEventListener('change', handleNarrowChange)
  narrowQuery = null
})

defineExpose<QueryTableExpose>({
  refresh,
  reset,
  getParams: buildParams,
  clearSelection,
})
</script>

<template>
  <!-- QueryTable = 卡片（.panel）+ 四段式骨架（.qt）：查询区 → 工具栏 → 表格 → 分页 -->
  <div class="query-table panel qt" :class="{ 'query-table--fit-height': fitHeight }">
    <div v-if="showSearch && fields.length > 0" class="query-table__search">
      <SearchFormElement
        v-model="searchValues"
        class="query-table__search-form"
        :fields="fields"
        :columns="searchColumns"
        :label-width="labelWidth"
        :search-icon="Search"
        :reset-icon="RefreshLeft"
        @search="handleSearch"
        @reset="handleSearchReset"
      />
    </div>

    <div v-if="showSearch && fields.length > 0" class="qt-divider" />

    <div v-if="$slots.toolbar" :class="['qt-toolbar', toolbarClass]">
      <slot name="toolbar" />
    </div>

    <div v-if="$slots.toolbar" class="qt-divider" />

    <div ref="tableWrapRef" class="query-table__table qt-table-wrap">
      <ElTable
        ref="tableRef"
        v-loading="loading"
        element-loading-text="加载中"
        :data="list"
        :height="tableHeight"
        :row-key="rowKey"
        :tree-props="tree ? { children: childrenKey } : undefined"
        :default-expand-all="tree ? defaultExpandAll : false"
        :default-sort="tableDefaultSort"
        :indent="tree ? treeIndent : undefined"
        :border="border"
        :empty-text="emptyText"
        @selection-change="handleSelectionChange"
        @sort-change="handleSortChange"
        @filter-change="handleFilterChange"
      >
        <ElTableColumn v-if="selectable" type="selection" width="48" fixed="left" />
        <ElTableColumn
          v-for="column in columns"
          :key="column.key"
          :prop="column.dataIndex ?? column.key"
          :label="column.title"
          :width="column.width"
          :min-width="column.minWidth"
          :align="column.align"
          :fixed="column.fixed"
          :sortable="column.sortable ? 'custom' : false"
          :filters="column.filters"
          :column-key="column.key"
          :filter-multiple="column.filterMultiple ?? false"
          :filtered-value="column.filters ? filters[column.key] ?? [] : undefined"
          :show-overflow-tooltip="column.ellipsis ?? false"
        >
          <template #default="{ row, $index }">
            <!--
              单元格插槽名严格等于 `cell-${column.key}`：列 key 一旦含下划线，
              插槽必须写 `#cell-xxx_yyy`（写成连字符会静默失配，退回空文本）。
            -->
            <slot
              v-if="$slots[`cell-${column.key}`]"
              :name="`cell-${column.key}`"
              :row="(row as Row)"
              :index="$index"
            />
            <template v-else>{{ cellText(column, row) }}</template>
          </template>
        </ElTableColumn>

        <template #empty>
          <slot name="empty">{{ emptyText }}</slot>
        </template>
      </ElTable>
    </div>

    <div v-if="showPagination" class="query-table__pagination qt-pager">
      <span class="qt-total">共 {{ total }} 条</span>
      <ElPagination
        :current-page="page"
        :page-size="pageSize"
        :total="total"
        :page-sizes="pageSizes"
        :layout="paginationLayout"
        :pager-count="isNarrow ? 5 : 7"
        @current-change="handlePageChange"
        @size-change="handlePageSizeChange"
      />
    </div>
  </div>
</template>

<style scoped lang="scss">
// 布局骨架（.panel / .qt / .qt-*）来自 styles/ui.scss，这里只处理组件特有的细节。
.query-table {
  overflow: hidden;
}

.query-table--fit-height {
  flex: 1;
  min-height: 0;
}

.query-table--fit-height .query-table__table {
  flex: 1;
  min-height: 160px;
  overflow: hidden;
}

// ---- 查询区：标签左置、输入占满、按钮右对齐；左右内边距与工具栏一致，表格本身贴边 ----
.query-table__search {
  flex: none;
  width: 100%;
  padding: 0 20px;
}

.query-table__search-form :deep(.el-form) {
  width: 100%;
}

.query-table__search-form :deep(.el-row) {
  row-gap: 12px;
}

.query-table__search-form :deep(.el-col) {
  display: flex;
  align-items: flex-end;
}

.query-table__search-form :deep(.el-form-item) {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  margin-bottom: 0;
}

.query-table__search-form :deep(.el-form-item__label) {
  min-width: 62px;
  padding: 0;
  color: var(--t2);
  font-size: 13px;
  font-weight: 400;
  line-height: 38px;
  text-align: left;
  white-space: nowrap;
}

.query-table__search-form :deep(.el-form-item__content) {
  flex: 1;
  min-width: 0;
  margin-left: 0;
}

.query-table__search-form :deep(.el-input__wrapper),
.query-table__search-form :deep(.el-select__wrapper) {
  min-height: 38px;
}

// ---- 工具栏 ----
.query-table__toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
}

.query-table__toolbar--right {
  justify-content: flex-end;
}

.query-table__toolbar :deep(.el-button + .el-button) {
  margin-left: 0;
}

// ---- 表格区：去掉 Element Plus 的默认外边距，让表格贴到卡片左右边缘 ----
.query-table__table :deep(.el-table) {
  --el-table-border-color: var(--line);
  background: transparent;
}

.query-table__table :deep(.el-table__inner-wrapper::before) {
  display: none;
}

.query-table__table :deep(.el-table th.el-table__cell:first-child .cell),
.query-table__table :deep(.el-table td.el-table__cell:first-child .cell) {
  padding-left: 20px;
}

.query-table__table :deep(.el-table th.el-table__cell:last-child .cell),
.query-table__table :deep(.el-table td.el-table__cell:last-child .cell) {
  padding-right: 20px;
}

// ---- 分页：左侧总数、右侧页码 ----
.query-table__pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.query-table__pagination :deep(.el-pagination) {
  margin-left: auto;
}

@media (max-width: 860px) {
  .query-table__search-form :deep(.el-form-item) {
    gap: 8px;
  }

  .query-table__pagination {
    justify-content: flex-end;
  }

  .query-table__pagination .qt-total {
    display: none;
  }
}
</style>


