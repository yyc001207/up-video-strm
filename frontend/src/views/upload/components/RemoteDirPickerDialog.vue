<script setup lang="ts">
/**
 * 选择远端目录弹框内容：父级目录下拉 + DirTreePanel 单选，选中后由页面回填并关闭弹框。
 */
import { computed, ref } from 'vue'
import DirTreePanel from '@/components/DirTreePanel.vue'
import { normalizeRemoteDir } from '@/utils/uploadPath'

interface RemoteTaskFormState {
  remote_dir: string
  name: string
}

const props = defineProps<{
  form: RemoteTaskFormState
  serverId: number | null
  parentOptions: string[]
  initialParentDir: string
  onParentChange: () => void
  onPick: (path: string) => void
}>()

const parentDir = ref(props.initialParentDir)

/** 目录树单选：与表单的 remote_dir 双向同步（树节点路径不带前导 /）。 */
const dirSelection = computed<string[]>({
  get: () => (props.form.remote_dir ? [props.form.remote_dir.replace(/^\/+/, '')] : []),
  set: value => {
    props.form.remote_dir = value[0] ? normalizeRemoteDir(value[0]) : ''
  }
})
</script>

<template>
  <el-form label-width="96px">
    <el-form-item label="父级目录">
      <el-select
        v-model="parentDir"
        placeholder="请选择父级目录"
        style="width: 100%"
        @change="onParentChange"
      >
        <el-option v-for="dir in parentOptions" :key="dir" :label="dir" :value="dir" />
      </el-select>
      <div class="form-tip">与 STRM 任务使用同一目录选择器；上传任务只能选择一个目录</div>
    </el-form-item>
    <el-form-item label="选择目录">
      <DirTreePanel
        v-model="dirSelection"
        :server-id="serverId"
        :parent-dir="parentDir"
        single
        @pick="onPick"
      />
    </el-form-item>
  </el-form>
</template>

<style scoped lang="scss">
.form-tip {
  margin-top: 4px;
  color: var(--t4);
  font-size: 12px;
  line-height: 1.5;
}
</style>
