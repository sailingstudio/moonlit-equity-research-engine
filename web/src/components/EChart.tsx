import { BarChart, LineChart } from 'echarts/charts'
import { GridComponent, LegendComponent, MarkLineComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import type { EChartsOption } from 'echarts'
import { useEffect, useRef } from 'react'

echarts.use([
  LineChart,
  BarChart,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  TooltipComponent,
  CanvasRenderer,
])

type Props = {
  option: EChartsOption
  height?: number | string
  className?: string
}

export function EChart({ option, height = 320, className }: Props) {
  const container = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (!container.current) return
    const chart = echarts.init(container.current, undefined, {
      renderer: 'canvas',
      devicePixelRatio: Math.min(window.devicePixelRatio || 1, 2),
    })
    const observer = new ResizeObserver(() => chart.resize())
    observer.observe(container.current)
    return () => {
      observer.disconnect()
      chart.dispose()
    }
  }, [])

  useEffect(() => {
    if (!container.current) return
    const chart = echarts.getInstanceByDom(container.current)
    chart?.setOption(option, { notMerge: true, lazyUpdate: true })
  }, [option])

  return <div ref={container} className={className} style={{ height, width: '100%' }} role="img" aria-label="Interactive analytical chart" />
}
