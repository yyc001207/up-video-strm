<script setup lang="ts">
/**
 * 自动追更任务新建 / 编辑抽屉内容：绑定任务下拉与上传 / 生成参数。
 * 表单校验与提交由页面通过 openDrawer 的 onConfirm 处理。
 */
import { computed, ref } from 'vue'
import type { FormInstance, FormRules } from 'element-plus'
import type {
  AutomationOpenListTaskOption,
  AutomationTaskPayload,
  AutomationUploadTaskOption
} from '@/types/automation'

const props = defineProps<{
  form: AutomationTaskPayload
  uploadOptions: AutomationUploadTaskOption[]
  openlistOptions: AutomationOpenListTaskOption[]
}>()

const formRef = ref<FormInstance>()

/** 任务名称：直接沿用所选 STRM 任务的名称。 */
const derivedName = computed(
  () => props.openlistOptions.find(item => item.id === props.form.openlist_task_id)?.name ?? ''
)

const formRules: FormRules = {
  upload_task_id: [{ required: true, message: '请选择上传任务', trigger: 'change' }],
  openlist_task_id: [{ required: true, message: '请选择 STRM 任务', trigger: 'change' }]
}

/** 供页面在提交前校验表单 */
async function validate(): Promise<boolean> {
  const valid = await formRef.value?.validate().catch(() => false)
  return Boolean(valid)
}

defineExpose({ validate })
</script>

<template>
  <el-form ref="formRef" :model="form" :rules="formRules" label-position="top">
    <el-form-item label="任务名称">
      <el-input :model-value="derivedName" disabled placeholder="选择 STRM 任务后自动沿用其名称" />
      <div class="form-tip">任务名称直接沿用所选 STRM 任务的名称，无需单独填写</div>
    </el-form-item>

    <el-form-item label="上传任务" prop="upload_task_id">
      <el-select v-model="form.upload_task_id" filterable placeholder="选择已配置的上传任务" style="width: 100%">
        <el-option
          v-for="option in uploadOptions"
          :key="option.id"
          :label="option.name"
          :value="option.id"
          :disabled="!!option.bound_by"
        >
          <div class="option-row">
            <span>{{ option.name }}</span>
            <span class="option-row__hint">
              {{ option.bound_by ? `已绑定：${option.bound_by}` : option.remote_dir || '未设置远端目录' }}
            </span>
          </div>
        </el-option>
      </el-select>
    </el-form-item>

    <el-form-item label="STRM 任务" prop="openlist_task_id">
      <el-select v-model="form.openlist_task_id" filterable placeholder="选择已配置的 STRM 任务" style="width: 100%">
        <el-option
          v-for="option in openlistOptions"
          :key="option.id"
          :label="option.name"
          :value="option.id"
          :disabled="!!option.bound_by"
        >
          <div class="option-row">
            <span>{{ option.name }}</span>
            <span class="option-row__hint">
              {{ option.bound_by ? `已绑定：${option.bound_by}` : option.process_path || '未设置处理路径' }}
            </span>
          </div>
        </el-option>
      </el-select>
    </el-form-item>

    <div class="form-tip">
      保存时校验：上传任务与 STRM 任务必须同服务器，且上传任务的远端目录位于 STRM 任务扫描路径之下。
    </div>

    <div class="form-section">上传参数</div>
    <el-row :gutter="16">
      <el-col :span="12">
        <el-form-item label="上传并发数" prop="upload_concurrency">
          <el-input-number v-model="form.upload_concurrency" :min="1" :max="8" controls-position="right" />
        </el-form-item>
      </el-col>
      <el-col :span="12">
        <el-form-item label="失败重试次数" prop="upload_retry_times">
          <el-input-number v-model="form.upload_retry_times" :min="0" :max="10" controls-position="right" />
        </el-form-item>
      </el-col>
    </el-row>

    <div class="form-section">STRM 生成参数</div>
    <el-form-item label="生成模式" prop="openlist_mode">
      <el-select v-model="form.openlist_mode" style="width: 100%">
        <el-option label="增量（仅新增/变更文件）" value="incremental" />
        <el-option label="全量重新生成" value="full" />
        <el-option label="仅生成 STRM" value="strm_only" />
      </el-select>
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

.form-section {
  margin: 20px 0 12px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
  color: var(--t2);
  font-size: 13px;
  font-weight: 600;
}

.option-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  width: 100%;
}

.option-row__hint {
  color: var(--t3);
  font-size: 12px;
}
</style>
