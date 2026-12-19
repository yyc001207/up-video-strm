<script setup lang="ts">
/**
 * 命名规则新建 / 编辑抽屉内容：表单校验与预览区域，提交由页面通过 openDrawer 的 onConfirm 处理。
 */
import { ref } from 'vue'
import type { FormInstance, FormRules } from 'element-plus'
import type { UploadRenamePreviewResponse, UploadRenameRuleCreate } from '@/types/uploader'

interface RenamePreviewState {
  filename: string
  season: number
  start_episode: number
  result: UploadRenamePreviewResponse | null
}

defineProps<{
  form: UploadRenameRuleCreate
  preview: RenamePreviewState
  onPreview: () => void
}>()

const formRef = ref<FormInstance>()

const formRules: FormRules = {
  name: [{ required: true, message: '请输入规则名称', trigger: 'blur' }],
  template: [{ required: true, message: '请输入命名模板', trigger: 'blur' }]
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
    <el-form-item label="规则名称" prop="name">
      <el-input v-model="form.name" placeholder="例如：默认 SxxExx" maxlength="64" />
    </el-form-item>
    <el-form-item label="命名模板" prop="template">
      <el-input v-model="form.template" placeholder="S{season:02}E{episode:02}.{ext}" />
      <div class="form-tip">
        可用变量：{season}（输出季数）、{episode}（换算后的季内集号）、{ext}（扩展名）；必须同时包含
        episode 与 ext，最终输出需为 SxxExx.ext 形式。
      </div>
    </el-form-item>
    <el-form-item label="集数提取正则（可选）">
      <el-input
        v-model="form.episode_pattern"
        placeholder="留空使用默认规则；至少包含 1 个分组，取第 1 个分组作为集号"
        clearable
        maxlength="256"
      />
      <div class="form-tip">
        留空表示使用默认集数解析；填写后只按该正则提取（取第 1 个分组），例如
        <code>- (\d{1,4}) \(</code> 可从 <code>Show - 13 (1080p).mp4</code> 中提取 13。
      </div>
    </el-form-item>

    <div class="preview">
      <div class="preview__header">
        <span class="preview__title">预览</span>
        <button class="btn btn--sm" type="button" @click="onPreview">预览</button>
      </div>
      <div class="preview__form">
        <el-input v-model="preview.filename" placeholder="原始文件名，如 Show.S01E13.mp4" />
        <el-input-number v-model="preview.season" :min="1" :max="99" controls-position="right" />
        <el-input-number v-model="preview.start_episode" :min="1" :max="9999" controls-position="right" />
      </div>
      <div v-if="preview.result" class="preview__result">
        <template v-if="preview.result.matched">
          <span class="preview__ok">{{ preview.result.output_name }}</span>
          <span class="preview__meta">（绝对集号 {{ preview.result.episode }}）</span>
        </template>
        <span v-else class="preview__fail">{{ preview.result.reason || '无法解析集数' }}</span>
      </div>
    </div>
  </el-form>
</template>

<style scoped lang="scss">
.form-tip {
  margin-top: 4px;
  color: var(--t4);
  font-size: 12px;
  line-height: 1.5;
}

.preview {
  margin-top: 12px;
  padding: 12px;
  border: 1px dashed var(--line-2);
  border-radius: var(--r);

  &__header {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  &__title {
    color: var(--t1);
    font-size: 13px;
    font-weight: 600;
  }

  &__form {
    display: flex;
    gap: 8px;
    margin-top: 8px;
  }

  &__result {
    margin-top: 8px;
    font-size: 13px;
  }

  &__ok {
    color: var(--success);
    font-family: var(--mono);
    font-weight: 600;
  }

  &__meta {
    color: var(--t3);
  }

  &__fail {
    color: var(--warning);
  }
}
</style>
