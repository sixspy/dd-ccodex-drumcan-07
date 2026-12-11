window.DrumPages = window.DrumPages || {};

window.DrumPages.LoadPage = {
  props: ["token", "active"],
  data: function () {
    return {
      channels: [],
      attribution: [],
      windowMs: 1000,
      armed: 0,
      message: "",
    };
  },
  watch: {
    active: function (value) {
      if (value) this.reload();
    },
  },
  mounted: function () {
    this.reload();
  },
  methods: {
    async reload() {
      const result = await window.DrumApi("/api/loadboard?window_ms=" + this.windowMs, {}, this.token);
      if (result.status !== 200) {
        this.message = "负载板没有取到数";
        return;
      }
      this.channels = result.data.channels || [];
      this.armed = result.data.armed_cuts || 0;
      const belong = await window.DrumApi("/api/registry/attribution", {}, this.token);
      this.attribution = (belong.data && belong.data.rows) || [];
      this.message = "";
    },
    width(item) {
      const pct = Math.max(0, Math.min(item.load_pct, 100));
      return pct + "%";
    },
    mark(item) {
      return Math.max(0, Math.min(item.threshold_pct, 100)) + "%";
    },
    barWidth(row) {
      const pct = Math.max(0, Math.min(row.share_pct, 100));
      return pct + "%";
    },
  },
  template: `
    <section class="duct-wrap" style="padding:16px 18px 28px">
      <h2>总线负载板</h2>
      <p>灯色按占用时间除以窗口。越过门槛是越阈，不会再亮成平稳绿。</p>
      <div class="filters">
        <label>窗口毫秒 <input v-model.number="windowMs" type="number" min="100" /></label>
        <button class="line" type="button" @click="reload">重算</button>
        <span class="mono">切口武装 {{ armed }}</span>
      </div>
      <article v-for="item in channels" :key="item.channel" class="duct">
        <header>
          <strong>{{ item.channel }} · {{ item.note }}</strong>
          <span class="lamp" :class="item.tone">{{ item.lamp }} {{ item.load_pct }}%</span>
        </header>
        <div class="track">
          <div class="fill" :class="item.tone" :style="{ width: width(item) }"></div>
          <i class="mark" :style="{ left: mark(item) }"></i>
        </div>
        <p class="mono">
          门槛 {{ item.threshold_pct }}%　标称采样 {{ item.sample_nominal }}　数据采样 {{ item.sample_data }}
          · 标称位 {{ item.nom_bits }}　数据位 {{ item.dat_bits }}
        </p>
        <div class="exclusive">
          <h3>独占负载栏</h3>
          <p class="mono hint">一个标识只挂一台独占电控；被拒的挑战者只记拒写，不会亮独占。</p>
          <div v-for="row in item.exclusive" :key="row.arbitration_id + '-' + row.extended" class="excl-row">
            <span class="mono">{{ row.arbitration_hex }}</span>
            <span class="tag" :class="{ off: !row.exclusive || !row.holder }">{{ row.exclusive && row.holder ? "独占" : "无独占" }}</span>
            <span class="holder">{{ row.holder || "—" }}</span>
            <span class="mono">{{ row.state }}</span>
            <div class="track slim">
              <div class="fill calm" :style="{ width: barWidth(row) }"></div>
            </div>
            <span class="mono">{{ row.share_pct }}%</span>
            <span class="mono">拒写 {{ row.rejected }}</span>
          </div>
          <p v-if="!item.exclusive || !item.exclusive.length" class="mono hint">本通道还没有登记的标识。</p>
        </div>
      </article>

      <article class="duct">
        <header><strong>电控归属面</strong></header>
        <p class="mono hint">归属以登记册为锚、正式册落笔为证；同一标识至多一台独占在线。</p>
        <table>
          <thead>
            <tr><th>通道</th><th>标识</th><th>登记主</th><th>归属</th><th>状态</th><th>册页</th><th>被拒挑战者</th></tr>
          </thead>
          <tbody>
            <tr v-for="row in attribution" :key="row.channel + '-' + row.arbitration_id + '-' + row.extended">
              <td>{{ row.channel }}</td>
              <td class="mono">{{ row.arbitration_hex }}</td>
              <td>{{ row.owner }}</td>
              <td>{{ row.holder || "—" }}</td>
              <td><span class="tag" :class="{ off: row.state !== '独占在线' }">{{ row.state }}</span></td>
              <td>{{ row.folio_pages }}</td>
              <td>
                <span v-for="ch in row.challengers" :key="ch.ecu_name" class="mono">
                  {{ ch.ecu_name }}×{{ ch.count }}
                </span>
                <span v-if="!row.challengers.length" class="mono">无</span>
              </td>
            </tr>
          </tbody>
        </table>
      </article>
      <p v-if="message" class="banner bad">{{ message }}</p>
    </section>
  `,
};
