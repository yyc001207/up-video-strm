<script setup lang="ts">
/**
 * 快速添加任务抽屉内容：父级目录、目录树勾选、限流参数与创建预览。
 * 状态由页面持有，勾选变化通过响应式 getter 驱动预览与底部按钮。
 */
import { Delete, Plus } from '@element-plus/icons-vue'
import DirTreePanel from '@/components/DirTreePanel.vue'

interface QuickAddState {
  parentDir: string
  selected: string[]
  pauseCount: number | null
  pauseTime: string
  includeParent: boolean
  withParent: boolean
}

interface QuickPreviewItem {
  path: string
  name: string
  process_path: string
  output_dir: string
}

defineProps<{
  state: QuickAddState
  hasServer: boolean
  serverId: number | null
  getParentOptions: () => string[]
  getPreview: () => QuickPreviewItem[]
  onAddParentDir: () => void
  onRemovePreview: (path: string) => void
}>()
</script>

<template>
  <el-form label-width="96px">
    <el-form-item label="父级目录">
      <div class="parent-row">
        <el-select v-model="state.parentDir" placeholder="请选择父级目录" class="parent-select">
          <el-option v-for="dir in getParentOptions()" :key="dir" :label="dir" :value="dir" />
        </el-select>
        <button class="btn btn--sm" type="button" @click="onAddParentDir">
          <el-icon :size="14"><Plus /></el-icon>
          新增
        </button>
      </div>
      <div v-if="!hasServer" class="field-msg">请先在「连接与格式」新增服务器</div>
      <div v-else-if="!getParentOptions().length" class="field-msg">
        当前服务器未配置父级目录，可点击「新增」快速添加
      </div>
    </el-form-item>

    <el-form-item label="选择目录">
      <DirTreePanel v-model="state.selected" :server-id="serverId" :parent-dir="state.parentDir" />
      <el-checkbox v-model="state.includeParent" :disabled="!state.parentDir" class="quick-option">
        同时把父级目录「{{ state.parentDir || '—' }}」本身作为一条任务
      </el-checkbox>
      <el-checkbox v-model="state.withParent" :disabled="!state.parentDir" class="quick-option">
        输出目录带父级目录（选中以父级目录开头，如 /emby/电视剧；不选以一级子目录开头，如 /电视剧）
      </el-checkbox>
      <div class="field-msg">勾选目录后点击下方「添加任务」，每个目录生成一条任务</div>
    </el-form-item>

    <el-form-item label="限流间隔">
      <el-input-number
        v-model="state.pauseCount"
        :min="1"
        :max="100000"
        placeholder="用全局"
        class="pause-count"
      />
      <div class="field-msg">留空则使用连接与格式；每隔 N 个文件暂停一次</div>
    </el-form-item>

    <el-form-item label="限流暂停">
      <el-input v-model="state.pauseTime" placeholder="用全局，如 0,3,5" maxlength="512" />
      <div class="field-msg">秒，逗号分隔；随机暂停其中一项；填 0 表示不限流</div>
    </el-form-item>

    <el-form-item v-if="getPreview().length" label="添加预览">
      <el-table :data="getPreview()" size="small" max-height="220">
        <el-table-column label="任务名称" prop="name" min-width="110" show-overflow-tooltip />
        <el-table-column label="处理路径" prop="process_path" min-width="150" show-overflow-tooltip />
        <el-table-column label="输出目录" prop="output_dir" min-width="150" show-overflow-tooltip />
        <el-table-column label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <button class="btn btn--text is-danger" type="button" @click="onRemovePreview(row.path)">
              <el-icon :size="13"><Delete /></el-icon>
              删除
            </button>
          </template>
        </el-table-column>
      </el-table>
    </el-form-item>
  </el-form>
</template>

<style scoped lang="scss">
.parent-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}

.parent-select {
  flex: 1;
  min-width: 0;
}

.quick-option {
  margin-top: 8px;
}

.pause-count {
  width: 200px;
}
</style>
