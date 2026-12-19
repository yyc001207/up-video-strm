<script setup lang="ts">
/**
 * 服务器新增 / 编辑抽屉内容：字段与提示保持原样，提交由页面通过 openDrawer 的 onConfirm 处理。
 */
interface ServerFormState {
  server_url: string
  token: string
  parent_dirs: string
  skip_validation: boolean
}

defineProps<{
  form: ServerFormState
  editing: boolean
}>()
</script>

<template>
  <el-form label-width="100px">
    <el-form-item label="服务器地址">
      <el-input v-model="form.server_url" placeholder="http://192.168.199.238:5244" maxlength="512" />
      <div class="remark">OpenList/AList 等 API 地址</div>
    </el-form-item>
    <el-form-item label="访问 Token">
      <el-input
        v-model="form.token"
        type="password"
        show-password
        autocomplete="new-password"
        :placeholder="editing ? '已设置，留空保持不变' : '请输入 Token'"
        maxlength="512"
      />
      <div class="remark">编辑时不回填，留空表示保持原 Token 不变</div>
    </el-form-item>
    <el-form-item label="父级目录">
      <el-input
        v-model="form.parent_dirs"
        type="textarea"
        :rows="3"
        placeholder="每行一个目录，自动补全 / 前缀，如：&#10;emby/音乐&#10;电影"
      />
      <div class="remark">无需手写 /（如 emby/音乐 → /emby/音乐）；保存时校验格式、存在性与读写权限</div>
    </el-form-item>
    <el-form-item label="跳过校验">
      <el-switch v-model="form.skip_validation" />
      <div class="remark">服务器暂时不可达时可跳过存在性/读写校验，格式校验始终执行</div>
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
