/*
 * @Author: Lumine-YC yyc_it@foxmail.com
 * @Date: 2026-12-02 15:42:02
 * @LastEditors: Lumine-YC yyc_it@foxmail.com
 * @LastEditTime: 2026-12-04 10:50:50
 * @Description: 查询表格的列配置、搜索参数、分页与实例方法类型
 */
import type { SearchField, SearchFormValues } from '../SearchForm/types'

/** 搜索字段与搜索值类型直接复用 SearchForm，避免两套类型不一致 */
export type { SearchField, SearchFormValues }

/** 表格行数据的基础类型 */
export type QueryTableRow = Record<string, unknown>

/** 列内容对齐方式 */
export type QueryTableAlign = 'left' | 'center' | 'right'

/** 表格工具栏对齐方式 */
export type QueryTableToolbarAlign = 'left' | 'right'

/** 排序方向，与业务接口的常见约定保持一致 */
export type QueryTableSortOrder = 'asc' | 'desc'

/** 列筛选选项 */
export interface QueryTableFilterOption {
  text: string
  value: string
}

/** 表格列配置 */
export interface QueryTableColumn {
  /** 列的稳定标识，排序、筛选回调与单元格插槽统一使用该值 */
  key: string
  /** 表头文案 */
  title: string
  /** 取值字段，未设置时使用 key */
  dataIndex?: string
  /** 固定列宽 */
  width?: number | string
  /** 最小列宽，用于窄屏横向滚动 */
  minWidth?: number
  /** 内容对齐方式 @default left */
  align?: QueryTableAlign
  /** 固定列位置 */
  fixed?: 'left' | 'right'
  /** 内容超出时是否省略并显示提示 */
  ellipsis?: boolean
  /** 是否支持排序，排序由 query 方法在服务端完成 */
  sortable?: boolean
  /** 筛选选项 */
  filters?: QueryTableFilterOption[]
  /** 筛选是否多选 @default false */
  filterMultiple?: boolean
  /**
   * 关联的搜索字段 name，设置后表头筛选与该搜索字段双向同步。
   * 单选搜索字段（select / radio）按单个值同步，多选字段（checkbox）按数组同步。
   */
  filterField?: string
}

/** 当前排序状态，仅支持单列排序 */
export interface QueryTableSort {
  /** 列的 key */
  field: string
  /** 排序方向 */
  order: QueryTableSortOrder
}

/** 组件内部维护并交给 query 的最终查询参数 */
export interface QueryTableParams {
  /** 当前页码，从 1 开始 */
  page: number
  /** 每页条数 */
  pageSize: number
  /** 排序状态，未排序时为 undefined */
  sort?: QueryTableSort
  /** 列筛选状态，key 为列 key，value 为选中的筛选值 */
  filters: Record<string, string[]>
  /** 搜索表单快照 */
  search: SearchFormValues
}

/** query 方法的返回值 */
export interface QueryTableResult<Row> {
  /** 当前页数据 */
  list: Row[]
  /** 满足条件的总条数 */
  total: number
}

/** 数据查询方法，接收最终查询参数 */
export type QueryTableQuery<Row> = (params: QueryTableParams) => Promise<QueryTableResult<Row>>

/** 组件 props */
export interface QueryTableProps<Row = QueryTableRow> {
  /** 列配置 */
  columns: QueryTableColumn[]
  /** 数据查询方法，组件内部只负责调用，不关心具体接口实现 */
  query: QueryTableQuery<Row>
  /** 搜索字段配置，复用 SearchForm；为空时不渲染搜索区 */
  fields?: SearchField[]
  /** 搜索表单初始值：首次查询、点击重置与「清除查询条件」都会回到这份默认值 */
  initialSearch?: SearchFormValues
  /**
   * 初始排序：表头显示对应排序图标，首次请求即带上该排序。
   * field 为列 key，未设置时不排序（表头无箭头）。
   */
  defaultSort?: QueryTableSort
  /** 搜索区每行字段数，推荐 1-4 @default 4 */
  searchColumns?: number
  /** 搜索表单标签宽度 @default auto */
  labelWidth?: string
  /** 是否显示搜索区 @default true */
  showSearch?: boolean
  /** 工具栏对齐方式 @default left */
  toolbarAlign?: QueryTableToolbarAlign
  /** 行数据主键字段名 @default id */
  rowKey?: string
  /** 是否显示行选择列 @default false */
  selectable?: boolean
  /** 初始每页条数 @default 10 */
  pageSize?: number
  /** 每页条数可选项 @default [10, 20, 50, 100] */
  pageSizes?: number[]
  /** 是否显示分页 @default true */
  showPagination?: boolean
  /** 空状态文案 @default 暂无数据 */
  emptyText?: string
  /** 是否显示表格边框 @default false */
  border?: boolean
  /** 是否以树形结构渲染数据 @default false */
  tree?: boolean
  /** 树形子节点字段名 @default children */
  childrenKey?: string
  /** 树形数据是否默认展开全部 @default true */
  defaultExpandAll?: boolean
  /** 树形层级缩进，单位像素 @default 16 */
  treeIndent?: number
  /**
   * 是否让表格高度跟随父容器。
   * 开启后父容器需要有确定高度，表头固定、表体按真实可用高度内部滚动。
   * @default false
   */
  fitHeight?: boolean
  /** 交互防抖时长（毫秒），作用于搜索、重置、翻页、排序与筛选 @default 300 */
  debounce?: number
}

/** 组件事件 */
export interface QueryTableEmits<Row = QueryTableRow> {
  /** 点击搜索按钮或回车时触发，参数已回到第一页 */
  (e: 'search', params: QueryTableParams): void
  /** 点击重置时触发，参数已回到第一页 */
  (e: 'reset', params: QueryTableParams): void
  /** 页码或每页条数变化时触发 */
  (e: 'page-change', params: QueryTableParams): void
  /** 排序变化时触发，取消排序时 params.sort 为 undefined */
  (e: 'sort-change', params: QueryTableParams): void
  /** 列筛选变化时触发 */
  (e: 'filter-change', params: QueryTableParams): void
  /** 每次请求发出前触发，用于同步地址栏、记录日志等最终参数处理 */
  (e: 'query-change', params: QueryTableParams): void
  /** 行选择变化时触发 */
  (e: 'selection-change', rows: Row[]): void
  /** 请求成功时触发 */
  (e: 'loaded', result: QueryTableResult<Row>): void
  /** 请求失败时触发，组件会把列表置空并结束加载状态 */
  (e: 'error', error: unknown): void
}

/** 通过 ref 暴露的公共方法 */
export interface QueryTableExpose {
  /** 使用当前参数立即刷新，会取消尚未执行的防抖请求 */
  refresh: () => Promise<void>
  /** 清空搜索条件、回到第一页并立即刷新，排序与列筛选保持不变 */
  reset: () => Promise<void>
  /** 获取当前最终查询参数的快照 */
  getParams: () => QueryTableParams
  /** 清空行选择 */
  clearSelection: () => void
}
