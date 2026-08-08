(function () {
  var style = getComputedStyle(document.documentElement);
  var accent = style.getPropertyValue('--accent').trim();
  var accent2 = style.getPropertyValue('--accent2').trim();
  var ink = style.getPropertyValue('--ink').trim();
  var muted = style.getPropertyValue('--muted').trim();
  var rule = style.getPropertyValue('--rule').trim();
  var bg2 = style.getPropertyValue('--bg2').trim();

  // --- Chart: Feature Completion Radar ---
  var radarEl = document.getElementById('chart-feature-radar');
  if (radarEl) {
    var radar = echarts.init(radarEl, null, { renderer: 'svg' });
    radar.setOption({
      animation: false,
      tooltip: { trigger: 'item', appendToBody: true },
      radar: {
        indicator: [
          { name: '基础设施', max: 100 },
          { name: '前端UI', max: 100 },
          { name: '后端API', max: 100 },
          { name: 'Agent引擎', max: 100 },
          { name: 'RAG系统', max: 100 },
          { name: '安全防护', max: 100 },
          { name: '监控运维', max: 100 },
          { name: 'CI/CD', max: 100 }
        ],
        shape: 'polygon',
        axisName: { color: ink, fontSize: 13 },
        splitArea: { areaStyle: { color: [bg2, '#fff'] } },
        splitLine: { lineStyle: { color: rule } },
        axisLine: { lineStyle: { color: rule } }
      },
      series: [{
        type: 'radar',
        data: [{
          value: [95, 80, 90, 75, 70, 85, 90, 85],
          name: '完成度',
          areaStyle: { color: accent + '33' },
          lineStyle: { color: accent, width: 2 },
          itemStyle: { color: accent }
        }]
      }]
    });
    window.addEventListener('resize', function () { radar.resize(); });
  }

  // --- Chart: Database Domain Distribution ---
  var dbEl = document.getElementById('chart-db-distribution');
  if (dbEl) {
    var dbChart = echarts.init(dbEl, null, { renderer: 'svg' });
    dbChart.setOption({
      animation: false,
      tooltip: { trigger: 'item', appendToBody: true },
      legend: { bottom: 0, textStyle: { color: muted, fontSize: 12 } },
      series: [{
        type: 'pie',
        radius: ['40%', '70%'],
        center: ['50%', '45%'],
        label: { color: ink, fontSize: 12 },
        labelLine: { lineStyle: { color: rule } },
        data: [
          { value: 8, name: 'Agent核心', itemStyle: { color: accent } },
          { value: 4, name: '对话/记忆', itemStyle: { color: accent2 } },
          { value: 3, name: 'RAG/知识库', itemStyle: { color: '#10b981' } },
          { value: 3, name: '工作流', itemStyle: { color: '#f59e0b' } },
          { value: 2, name: '安全/权限', itemStyle: { color: '#ef4444' } },
          { value: 3, name: '评测/反馈', itemStyle: { color: '#8b5cf6' } },
          { value: 2, name: 'RBAC', itemStyle: { color: '#6366f1' } }
        ]
      }]
    });
    window.addEventListener('resize', function () { dbChart.resize(); });
  }

  // --- Chart: Tech Stack Layer Bar ---
  var techEl = document.getElementById('chart-tech-layers');
  if (techEl) {
    var techChart = echarts.init(techEl, null, { renderer: 'svg' });
    techChart.setOption({
      animation: false,
      tooltip: { trigger: 'axis', appendToBody: true, axisPointer: { type: 'shadow' } },
      grid: { left: '15%', right: '10%', top: '5%', bottom: '10%' },
      xAxis: { type: 'value', max: 100, axisLabel: { color: muted, fontSize: 12 }, splitLine: { lineStyle: { color: rule } } },
      yAxis: {
        type: 'category',
        data: ['前端', 'API网关', '核心引擎', '数据层', '基础设施'],
        axisLabel: { color: ink, fontSize: 13 },
        axisLine: { lineStyle: { color: rule } }
      },
      series: [{
        type: 'bar',
        data: [
          { value: 80, itemStyle: { color: accent2 } },
          { value: 90, itemStyle: { color: accent } },
          { value: 75, itemStyle: { color: '#10b981' } },
          { value: 95, itemStyle: { color: '#f59e0b' } },
          { value: 90, itemStyle: { color: '#8b5cf6' } }
        ],
        barWidth: '50%',
        label: { show: true, position: 'right', color: ink, fontSize: 12, formatter: '{c}%' }
      }]
    });
    window.addEventListener('resize', function () { techChart.resize(); });
  }
})();
