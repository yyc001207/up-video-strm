<script setup lang="ts">
/**
 * 云盘上传任务新建 / 编辑抽屉内容：表单字段、远端目录提示与目录选择入口。
 * 校验与提交由页面通过 openDrawer 的 onConfirm 处理。
 */
import { computed, ref } from 'vue'
import { FolderOpened } from '@element-plus/icons-vue'
import type { FormInstance, FormRules } from 'element-plus'

interface UploadTaskFormState {
  name: string
  local_dir: string
  remote_dir: string
  server_id: number | null
  season: number
  start_episode: number
  rename_rule_id: number | null
}

const props = defineProps<{
  form: UploadTaskFormState
  rulesOptions: Array<{ label: string; value: number }>
  hasServer: boolean
  onBrowseRemote: () => void
  onPickLocal: () => void
}>()

const formRef = ref<FormInstance>()

const formRules: FormRules = {
  name: [{ required: true, message: '请先选择远端目录（名称自动生成）', trigger: 'change' }],
  local_dir: [{ required: true, message: '请输入本地目录', trigger: 'blur' }],
  remote_dir: [{ required: true, message: '请选择远端目录', trigger: 'change' }],
  season: [{ required: true, message: '请输入输出季数', trigger: 'change' }],
  start_episode: [{ required: true, message: '请输入源起始集号', trigger: 'change' }]
}

const remoteTip = computed(() => {
  if (!props.hasServer) {
    return '尚未配置 OpenList 服务器，请先在「连接与格式」中新增'
  }
  if (!props.form.remote_dir) {
    return '先选择远端目录，任务名称会自动生成；本地子目录结构会在远端原样保留'
  }
  return `远端路径 = ${props.form.remote_dir}/<本地子目录>/<重命名后的文件名>`
})

/** 供页面在提交前校验表单 */
async function validate(): Promise<boolean> {
  const valid = await formRef.value?.validate().catch(() => false)
  return Boolean(valid)
}

defineExpose({ validate })
</script>

<template>
  <el-form ref="formRef" :model="form" :rules="formRules" label-position="top">
    <el-form-item label="远端目录" prop="remote_dir">
      <div class="remote-picker">
        <el-input v-model="form.remote_dir" readonly placeholder="点击「浏览」选择远端目录" />
        <el-button :icon="FolderOpened" :disabled="!hasServer" @click="onBrowseRemote">浏览</el-button>
      </div>
      <div class="form-tip">{{ remoteTip }}</div>
    </el-form-item>
    <el-form-item label="本地目录" prop="local_dir">
      <div class="local-picker">
        <el-input v-model="form.local_dir" placeholder="例如：D:\\videos\\某剧" />
        <el-button :icon="FolderOpened" @click="onPickLocal">浏览</el-button>
      </div>
    </el-form-item>
    <el-form-item label="任务名称" prop="name">
      <el-input :model-value="form.name" disabled placeholder="选择远端目录后自动生成" />
      <div class="form-tip">与 STRM 任务命名规则一致：季文件夹取「上级文件夹名 + S季号」，其余取目录名</div>
    </el-form-item>
    <el-row :gutter="16">
      <el-col :span="12">
        <el-form-item label="输出季数" prop="season">
          <el-input-number v-model="form.season" :min="1" :max="99" controls-position="right" />
        </el-form-item>
      </el-col>
      <el-col :span="12">
        <el-form-item label="源起始集号" prop="start_episode">
          <el-input-number v-model="form.start_episode" :min="1" :max="9999" controls-position="right" />
        </el-form-item>
      </el-col>
    </el-row>
    <div class="form-tip">
      集号换算：季内集号 = 解析出的绝对集号 − 源起始集号 + 1（如起始 13 时 S01E13 → S02E01）。
    </div>
    <el-form-item label="命名规则" prop="rename_rule_id" class="rule-item">
      <el-select v-model="form.rename_rule_id" clearable placeholder="默认规则" style="width: 100%">
        <el-option
          v-for="option in rulesOptions"
          :key="option.value"
          :label="option.label"
          :value="option.value"
        />
      </el-select>
    </el-form-item>
  </el-form>
</template>

<style scoped lang="scss">
.local-picker,
.remote-picker {
  display: flex;
  gap: 8px;
  width: 100%;
}

.form-tip {
  margin-top: 4px;
  color: var(--t4);
  font-size: 12px;
  line-height: 1.5;
}

.rule-item {
  margin-top: 12px;
}
</style>
