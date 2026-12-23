import { defineConfig } from 'vitepress'

const REPO_URL = 'https://github.com/xiaoyuCR7/agent-harness-lab'
const SITE_URL = 'https://xiaoyucr7.github.io/agent-harness-lab'

export default defineConfig({
  base: '/agent-harness-lab/',
  srcDir: './src',
  cleanUrls: true,
  ignoreDeadLinks: false,
  lastUpdated: false,

  head: [
    ['link', { rel: 'icon', type: 'image/svg+xml', href: '/agent-harness-lab/favicon.svg' }],
    ['meta', { property: 'og:type', content: 'website' }],
    ['meta', { property: 'og:site_name', content: 'Agent Harness Lab' }],
    ['meta', { property: 'og:image', content: `${SITE_URL}/assets/social_preview.png` }],
    ['meta', { name: 'twitter:card', content: 'summary_large_image' }],
    ['meta', { name: 'twitter:image', content: `${SITE_URL}/assets/social_preview.png` }],
  ],

  themeConfig: {
    logo: '/favicon.svg',
    socialLinks: [{ icon: 'github', link: REPO_URL }],
    search: {
      provider: 'local',
      options: {
        locales: {
          'zh-CN': {
            translations: {
              button: {
                buttonText: '搜索文档',
                buttonAriaLabel: '搜索文档',
              },
              modal: {
                noResultsText: '无法找到相关结果',
                resetButtonTitle: '清除查询条件',
                footer: {
                  selectText: '选择',
                  navigateText: '切换',
                  closeText: '关闭',
                },
              },
            },
          },
        },
      },
    },
  },

  locales: {
    root: {
      label: 'English',
      lang: 'en-US',
      title: 'Agent Harness Lab',
      description:
        'Zero-framework Python coding-agent harness primitives, deterministic replay ablations, and deep-dive engineering tutorials.',
      themeConfig: {
        nav: [
          { text: 'Tutorial', link: '/guide/01-architecture-and-mental-model' },
          { text: 'Primitives', link: '/primitives/01-context-compaction' },
          { text: 'Benchmarks', link: '/benchmarks' },
          { text: 'Discussions', link: `${REPO_URL}/discussions` },
          { text: 'v0.3.0', link: `${REPO_URL}/releases/tag/v0.3.0` },
        ],
        sidebar: [
          {
            text: 'Engineering Tutorial',
            collapsed: false,
            items: [
              { text: '01 · Architecture & Mental Model', link: '/guide/01-architecture-and-mental-model' },
              { text: '02 · Tool Design & Schema Loading', link: '/guide/02-tool-design-and-schema-loading' },
              { text: '03 · Context & Memory Engineering', link: '/guide/03-context-and-memory-engineering' },
              { text: '04 · Subagents, Async & Isolation', link: '/guide/04-subagents-async-and-isolation' },
              { text: '05 · Control Loops, Retries & Budgets', link: '/guide/05-control-loops-retries-and-budgets' },
              { text: '06 · Security, Permissions & Sandboxing', link: '/guide/06-security-permissions-and-sandboxing' },
              { text: '07 · Evaluation, Observability & Ops', link: '/guide/07-evaluation-observability-and-ops' },
            ],
          },
          {
            text: 'Primitives Reference',
            collapsed: false,
            items: [
              { text: '01 · Context Compaction', link: '/primitives/01-context-compaction' },
              { text: '02 · Lazy Tool Schema', link: '/primitives/02-lazy-tool-schema' },
              { text: '03 · Output Pagination', link: '/primitives/03-output-pagination' },
              { text: '04 · Subagent Isolation', link: '/primitives/04-subagent-isolation' },
              { text: '05 · Loop Breaker', link: '/primitives/05-loop-breaker' },
              { text: '06 · Permission Sandbox', link: '/primitives/06-permission-sandbox' },
            ],
          },
          {
            text: 'Evaluation',
            collapsed: false,
            items: [{ text: 'Offline Replay Benchmarks', link: '/benchmarks' }],
          },
        ],
        editLink: {
          text: 'Edit this page on GitHub',
          pattern: ({ filePath }) => {
            const base = 'https://github.com/xiaoyuCR7/agent-harness-lab/edit/main/'
            const map: Record<string, string> = {
              '01-context-compaction': '01_context_compaction',
              '02-lazy-tool-schema': '02_lazy_tool_schema',
              '03-output-pagination': '03_output_pagination',
              '04-subagent-isolation': '04_subagent_isolation',
              '05-loop-breaker': '05_loop_breaker',
              '06-permission-sandbox': '06_permission_sandbox',
            }
            if (filePath.startsWith('guide/')) {
              return `${base}docs/en/${filePath.slice('guide/'.length)}`
            }
            if (filePath.startsWith('primitives/')) {
              const slug = filePath.slice('primitives/'.length).replace(/\.md$/, '')
              if (map[slug]) return `${base}primitives/${map[slug]}/README.md`
            }
            return `${base}README.md`
          },
        },
        footer: {
          message: 'Released under the MIT License.',
          copyright: 'Copyright © 2026 Evan A. Xiong',
        },
      },
    },

    'zh-CN': {
      label: '简体中文',
      lang: 'zh-CN',
      link: '/zh-CN/',
      title: 'Agent Harness Lab',
      description: '零框架 Python Coding Agent Harness 核心原语、离线确定性回放基准与 7 章深度中文工程教程。',
      themeConfig: {
        nav: [
          { text: '工程教程', link: '/zh-CN/guide/01-architecture-and-mental-model' },
          { text: '核心原语', link: '/zh-CN/primitives/01-context-compaction' },
          { text: '评测基准', link: '/zh-CN/benchmarks' },
          { text: '社区讨论', link: `${REPO_URL}/discussions` },
          { text: 'v0.3.0', link: `${REPO_URL}/releases/tag/v0.3.0` },
        ],
        sidebar: [
          {
            text: '工程教程（7 章）',
            collapsed: false,
            items: [
              { text: '01 · 架构与心智模型', link: '/zh-CN/guide/01-architecture-and-mental-model' },
              { text: '02 · 工具设计与 Schema 加载', link: '/zh-CN/guide/02-tool-design-and-schema-loading' },
              { text: '03 · 上下文与记忆工程', link: '/zh-CN/guide/03-context-and-memory-engineering' },
              { text: '04 · 子 Agent、异步与隔离', link: '/zh-CN/guide/04-subagents-async-and-isolation' },
              { text: '05 · 控制循环、重试与预算', link: '/zh-CN/guide/05-control-loops-retries-and-budgets' },
              { text: '06 · 安全、权限与沙箱', link: '/zh-CN/guide/06-security-permissions-and-sandboxing' },
              { text: '07 · 评估、可观测性与运维', link: '/zh-CN/guide/07-evaluation-observability-and-ops' },
            ],
          },
          {
            text: '原语参考（01–06）',
            collapsed: false,
            items: [
              { text: '01 · 上下文压缩', link: '/zh-CN/primitives/01-context-compaction' },
              { text: '02 · 延迟工具 Schema', link: '/zh-CN/primitives/02-lazy-tool-schema' },
              { text: '03 · 输出分页落盘', link: '/zh-CN/primitives/03-output-pagination' },
              { text: '04 · 子 Agent 隔离', link: '/zh-CN/primitives/04-subagent-isolation' },
              { text: '05 · 循环熔断器', link: '/zh-CN/primitives/05-loop-breaker' },
              { text: '06 · 权限沙箱', link: '/zh-CN/primitives/06-permission-sandbox' },
            ],
          },
          {
            text: '评测与基准',
            collapsed: false,
            items: [{ text: '离线确定性回放基准', link: '/zh-CN/benchmarks' }],
          },
        ],
        outline: {
          label: '本页目录',
          level: [2, 3],
        },
        docFooter: {
          prev: '上一页',
          next: '下一页',
        },
        darkModeSwitchLabel: '外观',
        sidebarMenuLabel: '目录',
        returnToTopLabel: '回到顶部',
        langMenuLabel: '切换语言',
        editLink: {
          text: '在 GitHub 上编辑此页',
          pattern: ({ filePath }) => {
            const base = 'https://github.com/xiaoyuCR7/agent-harness-lab/edit/main/'
            const map: Record<string, string> = {
              '01-context-compaction': '01_context_compaction',
              '02-lazy-tool-schema': '02_lazy_tool_schema',
              '03-output-pagination': '03_output_pagination',
              '04-subagent-isolation': '04_subagent_isolation',
              '05-loop-breaker': '05_loop_breaker',
              '06-permission-sandbox': '06_permission_sandbox',
            }
            if (filePath.startsWith('zh-CN/guide/')) {
              return `${base}docs/zh-CN/${filePath.slice('zh-CN/guide/'.length)}`
            }
            if (filePath.startsWith('zh-CN/primitives/')) {
              const slug = filePath.slice('zh-CN/primitives/'.length).replace(/\.md$/, '')
              if (map[slug]) return `${base}primitives/${map[slug]}/README.zh-CN.md`
            }
            return `${base}README.zh-CN.md`
          },
        },
        footer: {
          message: '基于 MIT 协议开源。',
          copyright: 'Copyright © 2026 Evan A. Xiong',
        },
      },
    },
  },
})
