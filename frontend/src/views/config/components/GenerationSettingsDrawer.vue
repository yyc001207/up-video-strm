<script setup lang="ts">
/**
 * 生成设置编辑抽屉内容：字段与提示保持原样，选择输出根目录由页面回调处理。
 */
import { FolderOpened } from '@element-plus/icons-vue'

interface GenerationFormState {
  max_concurrent: number
  pause_count: number
  pause_time: string
  disable_ssl_verify: boolean
  output_dir_prefix: string
  output_root: string
  openlist_remote_prefix: string
}

defineProps<{
  form: GenerationFormState
  onPick: () => void
}>()
</script>

<template>
  <el-form label-width="130px">
    <el-form-item label="同时执行任务个数">
      <el-input-number v-model="form.max_concurrent" :min="1" :max="100" />
      <div class="remark">限制同时运行的任务数量，超出排队等待</div>
    </el-form-item>
    <el-form-item label="限流间隔文件数">
      <el-input-number v-model="form.pause_count" :min="1" :max="100000" />
      <div class="remark">每隔 N 个文件限流暂停一次</div>
    </el-form-item>
    <el-form-item label="限流暂停时间">
      <el-input v-model="form.pause_time" placeholder="0,3,5" maxlength="512" />
      <div class="remark">秒，逗号分隔；随机暂停其中一项；填 0 表示不限流</div>
    </el-form-item>
    <el-form-item label="禁用 SSL 验证">
      <el-switch v-model="form.disable_ssl_verify" />
      <div class="remark">默认关闭（校验证书）；内网自签名 HTTPS 时开启可禁用验证</div>
    </el-form-item>
    <el-form-item label="输出目录前缀">
      <el-input v-model="form.output_dir_prefix" placeholder="如：/volume1/media（默认空）" maxlength="128" />
      <div class="remark">快速添加任务时拼接到输出目录前，默认空则不拼接</div>
    </el-form-item>
    <el-form-item label="输出根目录">
      <div class="path-row">
        <el-input v-model="form.output_root" placeholder="留空=程序目录下 output；如 D://Media//strm" maxlength="512" />
        <button class="btn btn--sm" type="button" @click="onPick">
          <el-icon :size="14"><FolderOpened /></el-icon>
          选择
        </button>
      </div>
      <div class="remark">任务输出目录以 / 开头时相对此目录生成；留空时相对程序目录下的 output 生成</div>
    </el-form-item>
    <el-form-item label="OpenList 远程目录前缀">
      <el-input
        v-model="form.openlist_remote_prefix"
        placeholder="如：/volume1/media（默认空）"
        maxlength="256"
      />
      <div class="remark">自动追更比对云端文件时拼接在任务输出目录前；留空表示从根目录直接匹配</div>
    </el-form-item>
  </el-form>
</template>

<style scoped lang="scss">
.path-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}

.path-row :deep(.el-input) {
  flex: 1;
}

.remark {
  color: var(--t3);
  font-size: 12px;
  line-height: 1.55;
}
</style>
