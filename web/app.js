/* VAM Mod 管理器 前端逻辑：QWebChannel 桥接 + Vue 视图 */
(function () {
  "use strict";

  const { createApp } = Vue;

  // ---------- 工具函数 ----------
  function formatSize(bytes) {
    if (!bytes && bytes !== 0) return "-";
    if (bytes < 1024) return bytes + " B";
    const units = ["KB", "MB", "GB", "TB"];
    let v = bytes;
    for (const u of units) {
      v /= 1024;
      if (v < 1024) return v.toFixed(1) + " " + u;
    }
    return v.toFixed(1) + " TB";
  }

  function shortHash(h) {
    return h ? h.slice(0, 8) : "-";
  }

  const STATUS_TEXT = {
    ok: "正常",
    missing: "缺依赖",
    mismatch: "版本不匹配",
    error: "解析失败",
  };

  // ---------- 应用根 ----------
  createApp({
    data() {
      return {
        bridge: null,
        bridgeError: "",
        sourceDir: "",
        scanning: false,
        progressPct: 0,
        progressMsg: "",
        currentView: "mods",
        views: [
          { key: "mods", label: "Mod 列表" },
          { key: "dups", label: "重复检测" },
          { key: "stats", label: "统计" },
        ],

        // 列表
        query: "",
        statusFilter: "all",
        sortKey: "name",
        authorFilter: "",
        vamFilter: "",
        authorOptions: [],
        vamOptions: [],
        panelOpen: false,
        currentDir: "",
        folders: [],
        mods: [],
        loading: false,
        previews: {},
        _queryTimer: null,

        // 重复
        dups: [],

        // 统计
        stats: { total: 0, authors: {}, licenses: {}, content: {} },

        // 详情
        detail: null,
        detailPreview: "",
        depGraph: { nodes: [], edges: [] },
        // 懒加载预览内部状态（非响应式）
        _thumbObserver: null,
        _thumbPending: {},
      };
    },

    methods: {
      statusText(s) { return STATUS_TEXT[s] || s || "-"; },
      formatSize,
      shortHash,

      // ---------- 桥接初始化 ----------
      initBridge() {
        if (!window.qt || !qt.webChannelTransport) {
          this.bridgeError = "QWebChannel 传输不可用";
          return;
        }
        new QWebChannel(qt.webChannelTransport, (channel) => {
          this.bridge = channel.objects.bridge;
          if (!this.bridge) {
            this.bridgeError = "未找到 bridge 对象";
            return;
          }
          this.bridge.scanFinished.connect(() => this.onScanFinished());
          this.bridge.scanProgress.connect((cur, total, msg) => {
            this.scanning = true;
            this.progressPct = total > 0 ? Math.round((cur / total) * 100) : 0;
            this.progressMsg = msg || (cur + "/" + total);
          });
          this.loadInitial();
        });
      },

      async loadInitial() {
        this.sourceDir = await this.callBridge(this.bridge.get_source_dir, []);
        this.loadStats();
        this.loadMods();
        this.loadFilterOptions();
        // 各视图数据懒加载
        this.loadDups();
      },

      callBridge(fn, args) {
        return new Promise((resolve, reject) => {
          try {
            fn.apply(this.bridge, args.concat([resolve]));
          } catch (e) {
            reject(e);
          }
        });
      },

      // ---------- 扫描 ----------
      startScan() {
        if (!this.bridge || this.scanning) return;
        this.scanning = true;
        this.progressPct = 0;
        this.progressMsg = "开始扫描...";
        this.bridge.scan();
      },

      onScanFinished() {
        this.scanning = false;
        this.progressMsg = "";
        this.currentDir = "";
        this.loadMods();
        this.loadStats();
        this.loadFilterOptions();
        this.loadDups();
      },

      async chooseDirectory() {
        // 前端无法弹原生对话框，走 bridge 调用 Python 侧 QFileDialog；
        // 选择后自动保存并重新扫描。
        if (!this.bridge) return;
        const dir = await this.callBridge(this.bridge.choose_directory_dialog, []);
        if (!dir) return;
        this.sourceDir = await this.callBridge(this.bridge.get_source_dir, []);
        this.startScan();
      },

      // ---------- 列表 ----------
      onQueryInput() {
        clearTimeout(this._queryTimer);
        this._queryTimer = setTimeout(() => this.loadMods(), 300);
      },

      switchView(key) {
        this.currentView = key;
        if (key === "stats") this.$nextTick(() => this.renderStats());
      },

      async loadMods() {
        this.loading = true;
        try {
          const r = await this.callBridge(this.bridge.get_dir_contents,
            [this.currentDir || "", this.query || "", this.statusFilter || "all",
             this.sortKey || "name", this.authorFilter || "", this.vamFilter || ""]);
          if (r && r.error) {
            // 越界/不存在 → 回退根目录
            this.currentDir = "";
            this.folders = [];
            this.mods = [];
            this.loading = false;
            return this.loadMods();
          }
          this.folders = (r && r.folders) || [];
          this.mods = (r && r.mods) || [];
          this.loadPreviews();
        } finally {
          this.loading = false;
        }
      },

      async openDir(folder) {
        this.currentDir = folder.rel_path || "";
        await this.loadMods();
        this.$nextTick(() => {
          const view = this.$el ? this.$el.querySelector(".view") : null;
          if (view) view.scrollTop = 0;
        });
      },

      async goUp() {
        if (!this.currentDir) return;
        const parts = this.currentDir.split("/");
        parts.pop();
        this.currentDir = parts.join("/");
        await this.loadMods();
      },

      goDir(index) {
        // 面包屑：点击第 i 级回到该层
        const parts = this.currentDir.split("/").filter(Boolean);
        this.currentDir = parts.slice(0, index).join("/");
        this.loadMods();
      },

      dirCrumbs() {
        // 面包屑各级 [{name, index}]；index 为点击后应停留的层级
        return this.currentDir.split("/").filter(Boolean)
          .map((name, i) => ({ name, index: i + 1 }));
      },

      async loadFilterOptions() {
        try {
          const opts = await this.callBridge(this.bridge.get_filter_options, []);
          this.authorOptions = opts.authors || [];
          this.vamOptions = opts.vam_versions || [];
        } catch (e) { /* 选项加载失败忽略 */ }
      },

      togglePanel() {
        this.panelOpen = !this.panelOpen;
      },

      resetFilters() {
        this.query = "";
        this.statusFilter = "all";
        this.sortKey = "name";
        this.authorFilter = "";
        this.vamFilter = "";
        this.loadMods();
      },

      filterSummary() {
        const parts = [];
        if (this.authorFilter) {
          parts.push("作者=" + (this.authorFilter === "__unknown__" ? "未知" : this.authorFilter));
        }
        if (this.vamFilter) {
          parts.push("兼容VAM=" + (this.vamFilter === "__unknown__" ? "未知" : this.vamFilter));
        }
        if (this.statusFilter !== "all") parts.push("状态=" + this.statusText(this.statusFilter));
        return parts.join(" · ");
      },

      async loadPreviews() {
        // 滚动懒加载：观察所有 .card-thumb，进入视口才拉缩略图
        this.$nextTick(() => {
          if (this._thumbObserver) this._thumbObserver.disconnect();
          this._thumbObserver = new IntersectionObserver((entries) => {
            for (const e of entries) {
              if (!e.isIntersecting) continue;
              const card = e.target;
              const fp = card.getAttribute('data-path');
              if (!fp || this.previews[fp] || this._thumbPending[fp]) continue;
              this._thumbPending[fp] = true;
              this.loadPreview(fp);
            }
          }, { rootMargin: '400px' });
          document.querySelectorAll('.card-thumb').forEach((el) => this._thumbObserver.observe(el));
        });
      },

      async loadPreview(filePath) {
        try {
          const url = await this.callBridge(this.bridge.get_preview_thumb, [filePath]);
          if (url) this.previews[filePath] = url;
        } catch (e) { /* 预览失败忽略 */ }
      },

      async cleanupCache() {
        if (!confirm('确认清理缓存？将删除磁盘上已不存在的 mod 记录及其缩略图。')) return;
        const r = await this.callBridge(this.bridge.cleanup_cache, []);
        alert(`已清理 ${r.removed_records} 条记录 / ${r.removed_thumbs} 张缩略图`);
        this.loadMods();
      },

      // ---------- 详情 ----------
      async openDetail(filePath) {
        const d = await this.callBridge(this.bridge.get_mod_detail, [filePath]);
        if (!d || !d.package) return;
        this.detail = d;
        this.detailPreview = "";
        try {
          this.detailPreview = await this.callBridge(this.bridge.get_preview, [filePath]);
        } catch (e) { /* ignore */ }
        this.depGraph = { nodes: [], edges: [] };
        this.loadDepGraph(filePath);
      },

      async loadDepGraph(filePath) {
        try {
          const g = await this.callBridge(this.bridge.get_mod_dependency_graph, [filePath]);
          this.depGraph = g || { nodes: [], edges: [] };
          this.$nextTick(() => this.renderDepGraph());
        } catch (e) { /* 图渲染失败忽略 */ }
      },

      renderDepGraph() {
        const el = this.$refs.depGraphEl;
        if (!el) return;
        const chart = echarts.init(el);
        const g = this.depGraph || { nodes: [], edges: [] };
        const nodes = g.nodes.map((n) => ({
          name: n.name,
          filePath: n.file_path || "",
          isMissing: n.is_missing,
          symbolSize: n.is_missing ? 14 : 20,
          itemStyle: n.is_missing ? { color: "#f38ba8" } : { color: "#89b4fa" },
        }));
        const edges = g.edges.map((e) => ({
          source: e.source,
          target: e.target,
          status: e.status,
          lineStyle: e.status === "missing"
            ? { color: "#f38ba8", type: "dashed" }
            : (e.status === "mismatch" ? { color: "#f9e2af", type: "solid" } : { color: "#a6adc8", type: "solid" }),
        }));
        if (nodes.length === 0) {
          nodes.push({ name: "无依赖", symbolSize: 20, itemStyle: { color: "#a6e3a1" } });
        }
        chart.setOption({
          tooltip: {
            formatter: (p) => {
              if (p.dataType === "node") {
                const n = p.data;
                return (n.isMissing ? "缺失依赖: " : "mod: ") + n.name;
              }
              const e = p.data;
              const label = e.status === "missing" ? "（缺失）"
                : e.status === "mismatch" ? "（版本不符）" : "";
              return e.source + " → " + e.target + label;
            },
          },
          series: [{
            type: "graph",
            layout: "force",
            roam: true,
            draggable: true,
            data: nodes,
            links: edges,
            label: { show: true, fontSize: 10, color: "#cdd6f4", overflow: "truncate", width: 80 },
            emphasis: { focus: "adjacency" },
            force: { repulsion: 220, edgeLength: [60, 150] },
          }],
        });
        chart.on("click", (p) => {
          const fp = p.data && p.data.filePath;
          if (!fp) return;
          this.closeDetail();
          this.openDetail(fp);
        });
        window._depGraphChart = chart;
      },

      closeDetail() {
        this.detail = null;
        this.detailPreview = "";
      },

      async exportMod() {
        // 反馈走原生弹窗（QMessageBox），返回值忽略
        if (!this.detail) return;
        await this.callBridge(this.bridge.export_mod, [this.detail.file_path]);
      },

      // ---------- 重复检测 ----------
      async loadDups() {
        this.dups = await this.callBridge(this.bridge.get_duplicates, []);
      },

      // ---------- 统计 ----------
      async loadStats() {
        this.stats = await this.callBridge(this.bridge.get_stats, []);
        if (this.currentView === "stats") this.$nextTick(() => this.renderStats());
      },

      renderStats() {
        const self = this;
        const makePie = (el, name, data) => {
          if (!el) return;
          const chart = echarts.init(el);
          chart.setOption({
            tooltip: { trigger: "item" },
            series: [{
              name,
              type: "pie",
              radius: "60%",
              data: Object.entries(data || {}).map(([k, v]) => ({ name: k, value: v })),
              label: { color: "#cdd6f4" },
            }],
          });
        };
        const makeBar = (el, data) => {
          if (!el) return;
          const chart = echarts.init(el);
          chart.setOption({
            tooltip: { trigger: "axis" },
            grid: { left: 70, right: 16, top: 10, bottom: 40 },
            xAxis: { type: "value" },
            yAxis: {
              type: "category",
              data: Object.entries(data || {}).map(([k]) => k),
              axisLabel: { color: "#a6adc8" },
            },
            series: [{
              type: "bar",
              data: Object.entries(data || {}).map(([, v]) => v),
              itemStyle: { color: "#89b4fa" },
            }],
          });
        };
        makePie(this.$refs.chartLicense, "许可证", this.stats.licenses);
        // 作者占比：数量>5 的作者单独扇区，≤5 归入「其他」
        const THRESH = 5;
        const authorPie = {};
        let otherCount = 0;
        for (const [k, v] of Object.entries(this.stats.authors || {})) {
          if (v > THRESH) authorPie[k] = v;
          else otherCount += v;
        }
        if (otherCount > 0) authorPie["其他"] = otherCount;
        makePie(this.$refs.chartContent, "作者占比", authorPie);
        makeBar(this.$refs.chartAuthor, this.stats.authors);
      },
    },

    mounted() {
      this.initBridge();
    },
  }).mount("#app");
})();
