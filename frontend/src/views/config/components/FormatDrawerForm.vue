<script setup lang="ts">
/**
 * 视频与字幕格式编辑抽屉内容：字段与提示保持原样，提交由页面通过 openDrawer 的 onConfirm 处理。
 */
interface FormatFormState {
  video_formats: string
  subtitle_formats: string
}

defineProps<{
  form: FormatFormState
}>()
</script>

<template>
  <el-form label-width="96px">
    <el-form-item label="视频格式">
      <el-input
        v-model="form.video_formats"
        placeholder="mp4,mkv,avi,wmv,flv,mov,webm,ts"
        maxlength="512"
      />
      <div class="remark">英文逗号分隔</div>
    </el-form-item>
    <el-form-item label="字幕格式">
      <el-input
        v-model="form.subtitle_formats"
        placeholder="srt,ass,ssa,sub,vtt"
        maxlength="512"
      />
      <div class="remark">英文逗号分隔</div>
    </el-form-item>
  </el-form>
</template>

<style scoped lang="scss">
.remark {
  color: var(--t3);
  font-size: 12px;
  line-height: 1.55;
}
</style>
