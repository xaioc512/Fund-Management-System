<template>
  <div class="ocr-page">
    <el-row :gutter="24">
      <el-col :span="12">
        <el-card shadow="never">
          <template #header>上传持仓截图</template>
          <el-upload drag :auto-upload="false" :on-change="handleFile" :limit="1" accept="image/*">
            <el-icon :size="48"><UploadFilled /></el-icon>
            <div class="upload-text">将支付宝/天天基金持仓截图拖到此处</div>
            <div class="upload-hint">支持 PNG / JPG，自动识别基金代码和金额</div>
          </el-upload>
          <el-button type="primary" @click="uploadAndOCR" :loading="loading" style="margin-top:16px;width:100%">
            开始识别
          </el-button>
        </el-card>
        <el-card shadow="never" style="margin-top:16px" v-if="rawText">
          <template #header>原始识别文本</template>
          <pre class="raw-text">{{ rawText }}</pre>
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card shadow="never">
          <template #header>识别结果 ({{ results.length }}条)</template>
          <el-table :data="results" stripe v-loading="loading">
            <el-table-column prop="fund_code" label="基金代码" width="100" />
            <el-table-column prop="fund_name" label="基金名称" min-width="140" />
            <el-table-column prop="buy_amount" label="持有金额" width="120">
              <template #default="{row}">¥{{ row.buy_amount?.toLocaleString() }}</template>
            </el-table-column>
            <el-table-column prop="return_pct" label="收益率" width="100">
              <template #default="{row}">{{ row.return_pct ? row.return_pct + '%' : '-' }}</template>
            </el-table-column>
          </el-table>
          <el-button type="success" @click="confirmImport" :disabled="results.length===0" style="margin-top:16px;width:100%">
            确认导入持仓
          </el-button>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import api from '@/api'

const file = ref<File | null>(null)
const loading = ref(false)
const results = ref<any[]>([])
const rawText = ref('')

function handleFile(uploadFile: any) { file.value = uploadFile.raw }

async function uploadAndOCR() {
  if (!file.value) { ElMessage.warning('请先选择图片'); return }
  loading.value = true
  try {
    const formData = new FormData()
    formData.append('file', file.value)
    const res = await api.post('/ocr/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    })
    results.value = res.data.data.results || []
    rawText.value = res.data.data.raw_text || ''
    ElMessage.success(`识别到 ${results.value.length} 条持仓记录`)
  } catch (e: any) { ElMessage.error('识别失败') }
  finally { loading.value = false }
}

async function confirmImport() {
  try {
    const res = await api.post('/ocr/confirm', results.value)
    ElMessage.success(res.data.message)
    results.value = []
  } catch (e: any) { ElMessage.error('导入失败') }
}
</script>

<style scoped>
.upload-text { font-size:16px; margin-top:12px }
.upload-hint { font-size:12px; color:var(--color-body); margin-top:4px }
.raw-text { font-size:12px; white-space:pre-wrap; max-height:300px; overflow-y:auto;
  background:var(--color-surface-soft); padding:12px; border-radius:4px }
</style>
