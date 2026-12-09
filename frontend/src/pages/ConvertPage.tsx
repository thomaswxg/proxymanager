import { useEffect, useState } from 'react'
import { Button, Card, Col, Input, Row, Select, Space, Tag, message } from 'antd'
import { CopyOutlined, DownloadOutlined } from '@ant-design/icons'
import { api, errorMessage } from '../api/client'

export function ConvertPage() {
  const [nodes, setNodes] = useState<any[]>([])
  const [selected, setSelected] = useState<string[]>([])
  const [fmt, setFmt] = useState('clash')
  const [output, setOutput] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    void (async () => {
      const { data } = await api.get('/nodes', { params: { page: 1, page_size: 100 } })
      setNodes(data.items)
      setSelected(data.items.map((n: any) => n.id))
    })()
  }, [])

  const generate = async () => {
    setLoading(true)
    try {
      const { data } = await api.post('/conversions/preview', { node_ids: selected, format: fmt })
      setOutput(data.content)
      if (data.skipped?.length) message.warning(`${data.skipped.length} 个节点因格式限制被跳过`)
    } catch (err) {
      message.error(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">配置转换</h1>
          <div className="page-sub">将统一节点转换为 Base64 / Clash-Mihomo / sing-box 配置</div>
        </div>
      </div>
      <Row gutter={16}>
        <Col xs={24} lg={8}>
          <Card className="stat-card" title="选择节点">
            <Select
              mode="multiple" style={{ width: '100%' }} value={selected} onChange={setSelected}
              options={nodes.map((n) => ({ value: n.id, label: `${n.name} (${n.protocol})` }))}
              maxTagCount={6}
            />
            <div style={{ marginTop: 16 }}>
              <Select
                style={{ width: '100%' }} value={fmt} onChange={setFmt}
                options={[{ value: 'base64', label: 'Base64 URI List' }, { value: 'clash', label: 'Clash / Mihomo YAML' }, { value: 'singbox', label: 'sing-box JSON' }]}
              />
            </div>
            <Button type="primary" block style={{ marginTop: 16 }} loading={loading} onClick={() => void generate()}>
              生成配置
            </Button>
            <div style={{ marginTop: 12, color: '#8c8c8c', fontSize: 12 }}>
              已选 {selected.length} / {nodes.length} 个节点
            </div>
          </Card>
        </Col>
        <Col xs={24} lg={16}>
          <Card
            className="stat-card"
            title={<Space>转换结果 {output && <Tag color="success">{fmt}</Tag>}</Space>}
            extra={output && (
              <Space>
                <Button size="small" icon={<CopyOutlined />} onClick={() => { void navigator.clipboard.writeText(output); message.success('已复制') }}>复制</Button>
                <Button size="small" icon={<DownloadOutlined />} onClick={() => {
                  const blob = new Blob([output], { type: 'text/plain' })
                  const a = document.createElement('a')
                  a.href = URL.createObjectURL(blob)
                  a.download = `proxymanager.${fmt === 'clash' ? 'yaml' : fmt === 'singbox' ? 'json' : 'txt'}`
                  a.click()
                }}>下载</Button>
              </Space>
            )}
          >
            {output ? <pre className="code-preview">{output}</pre> : <div style={{ color: '#bfbfbf', padding: 40, textAlign: 'center' }}>选择节点和格式后生成配置</div>}
          </Card>
        </Col>
      </Row>
    </div>
  )
}
