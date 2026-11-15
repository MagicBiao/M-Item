<template>
  <div class="m-page" v-if="full">
    <!-- 顶部 -->
    <div class="m-toolbar" style="margin-bottom:4px">
      <el-button text :icon="ArrowLeft" @click="$router.back()">返回</el-button>
      <el-button text @click="$router.push(listRoute)">{{ listLabel }}</el-button>
    </div>

    <el-alert v-if="full.sold_via_parent" type="warning" :closable="false" style="margin-bottom:14px">
      该物品随主物品「
      <router-link :to="`/items/${full.sold_via_parent.id}`">{{ full.sold_via_parent.name }}</router-link>
      」售出，售出信息请在主物品查看。
    </el-alert>
    <el-alert v-if="parentSold" type="info" :closable="false" style="margin-bottom:14px">
      主物品「
      <router-link :to="`/items/${full.parent.id}`">{{ full.parent.name }}</router-link>
      」已售出，本物品为其附属物。
    </el-alert>

    <div class="m-card m-card-pad">
      <div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap">
        <div>
          <h2 style="margin:0 0 6px;font-size:20px">
            {{ full.item.name }}
            <StatusTag :status="full.item.status" style="margin-left:6px" />
            <el-tag v-if="full.item.item_type === 'virtual'" size="small" effect="plain" style="margin-left:4px">
              虚拟 · {{ VIRTUAL_TYPE[full.item.virtual_type]?.label || '虚拟' }}
            </el-tag>
          </h2>
          <div class="m-sub">
            {{ full.category?.name || '未分类' }}
            <template v-if="full.item.location_path"> · 📍 {{ full.item.location_path }}</template>
            <template v-if="full.parent"> · 隶属：
              <router-link :to="`/items/${full.parent.id}`">{{ full.parent.name }}</router-link>
            </template>
          </div>
          <div style="margin-top:8px">
            <span v-for="t in full.tags" :key="t.id" class="m-tag-item">{{ t.name }}</span>
          </div>
        </div>
        <div class="m-flex">
          <el-dropdown @command="quickStatus">
            <el-button>{{ STATUS[full.item.status].label }}<el-icon><ArrowDown /></el-icon></el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item v-for="s in STATUS_OPTIONS" :key="s.value" :command="s.value"
                                  :disabled="s.value === full.item.status">{{ s.label }}</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <el-button type="primary" plain @click="$router.push(`/items/${id}/edit`)">编辑</el-button>
          <el-button type="danger" plain @click="del">删除</el-button>
        </div>
      </div>
    </div>

    <!-- 图片 + 信息 + 价值 -->
    <div style="display:grid;grid-template-columns:minmax(280px,380px) 1fr;gap:14px;margin-top:14px" class="detail-grid">
      <div class="m-card m-card-pad">
        <div class="m-title"><el-icon><Picture /></el-icon> 图片</div>
        <div v-if="!full.images.photos.length" class="m-empty-pic"
             style="width:100%;height:90px;margin-bottom:14px">
          暂无图片，点击下方添加
        </div>
        <div style="margin-bottom:14px">
          <ImageUploader :model-value="full.images.photos" ref-type="item_photo" :ref-id="id"
                         hint="添加物品图片" @update:model-value="(v) => (full.images.photos = v)" />
        </div>

        <el-divider style="margin:14px 0" />
        <div class="m-title"><el-icon><Ticket /></el-icon> 购买凭证 / 发票</div>
        <!-- 缩略图与预览统一由 ImageUploader 渲染（图片可预览，PDF 为文件卡片），避免同一批凭证重复显示 -->
        <ImageUploader :model-value="[...full.images.proofs, ...full.images.invoices]" ref-type="item_proof"
                       :ref-id="id" hint="添加凭证/发票(PDF)"
                       @update:model-value="reloadProofs" />
      </div>

      <div>
        <div class="m-card m-card-pad">
          <div class="m-title"><el-icon><InfoFilled /></el-icon> 基本信息</div>
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="购买日期">{{ fmtDate(full.item.purchase_date) }}</el-descriptions-item>
            <el-descriptions-item label="购买价格">{{ fmtMoney(full.item.purchase_price) }}</el-descriptions-item>
            <el-descriptions-item label="计价方式">{{ PRICING[full.item.pricing_method]?.label }}</el-descriptions-item>
            <el-descriptions-item label="保修至">
              <span :style="warrantyStyle">{{ fmtDate(full.item.warranty_end) }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="SN 码">{{ full.item.sn_code || '—' }}</el-descriptions-item>
            <el-descriptions-item label="使用次数">{{ full.item.use_count }}</el-descriptions-item>
          </el-descriptions>
          <p v-if="full.item.notes" style="margin:10px 0 0;white-space:pre-wrap" class="m-sub">{{ full.item.notes }}</p>
        </div>

        <!-- 到期/续费提醒（单次/包月/包年） -->
        <div v-if="['onetime', 'monthly', 'yearly'].includes(full.item.virtual_type)" class="m-card m-card-pad">
          <div class="m-title">
            <el-icon><Timer /></el-icon> {{ full.item.virtual_type === 'onetime' ? '到期提醒' : '订阅与续费' }}
          </div>
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="总成本">{{ fmtMoney(full.item.total_cost) }}</el-descriptions-item>
            <el-descriptions-item label="提醒类型">
              {{ { onetime: '单次（按到期日）', monthly: '包月（按月）', yearly: '包年（按年）' }[full.item.virtual_type] || '—' }}
            </el-descriptions-item>
            <el-descriptions-item :label="full.item.virtual_type === 'onetime' ? '到期日期' : '开始日期'">
              {{ fmtDate(full.item.renew_start_date || full.item.purchase_date) }}
            </el-descriptions-item>
            <el-descriptions-item :label="full.item.virtual_type === 'onetime' ? '到期状态' : '下次续费'">
              <span v-if="full.value.next_renewal" style="color:var(--el-color-primary);font-weight:600">
                {{ full.value.next_renewal }}
                <el-tag size="small" :type="remindTagType" style="margin-left:6px">{{ remindText }}</el-tag>
              </span>
              <span v-else>—</span>
            </el-descriptions-item>
          </el-descriptions>
        </div>

        <!-- 价值 -->
        <div class="m-card m-card-pad">
          <div class="m-title"><el-icon><Coin /></el-icon> 价值</div>
          <div style="display:flex;gap:14px;flex-wrap:wrap">
            <div class="val-box">
              <div class="m-sub">成本基准</div>
              <div class="val-num">{{ fmtMoney(full.value.cost) }}</div>
            </div>
            <div v-if="full.value.method === 'daily'" class="val-box">
              <div class="m-sub">日均成本{{ full.value.days ? `（${full.value.days} 天）` : '' }}</div>
              <div class="val-num">{{ full.value.daily_price != null ? `¥${full.value.daily_price}/天` : '—' }}</div>
            </div>
            <div v-if="full.value.method === 'per_use'" class="val-box">
              <div class="m-sub">次均成本（{{ full.value.use_count }} 次）</div>
              <div class="val-num">{{ full.value.per_use_price != null ? `¥${full.value.per_use_price}/次` : '—' }}</div>
            </div>
            <div v-if="full.value.method === 'none'" class="val-box">
              <div class="m-sub">计价方式</div>
              <div class="val-num" style="font-size:14px;color:var(--m-text2)">不计算</div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 记录 Tabs -->
    <div class="m-card" style="margin-top:14px;padding:10px 16px 16px">
      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <el-tab-pane :label="`购买记录 (${full.purchases.length})`" name="purchase">
          <div class="m-toolbar">
            <el-button type="primary" size="small" :icon="Plus"
                       @click="openPurchase(isRecharge ? 'recharge' : 'purchase')">
              {{ isRecharge ? '添加充值' : '添加购买记录' }}
            </el-button>
            <span class="m-sub">最终价 = 价格 − 优惠 − 返利 − e卡抵扣 + 运费</span>
          </div>
          <el-table :data="full.purchases" size="small">
            <el-table-column label="日期" width="105"><template #default="{ row }">{{ fmtDate(row.record_date) }}</template></el-table-column>
            <el-table-column label="描述" min-width="120">
              <template #default="{ row }">{{ row.title || (row.record_type === 'recharge' ? '充值' : '购买') }}</template>
            </el-table-column>
            <el-table-column prop="platform" label="平台" width="100" />
            <el-table-column prop="account" label="账号" width="100" />
            <el-table-column label="明细" min-width="220">
              <template #default="{ row }">
                <span class="m-sub">
                  价格 {{ fmtMoney(row.price) }}
                  <template v-if="row.discount"> · 优惠 -{{ row.discount }}</template>
                  <template v-if="row.rebate"> · 返利 -{{ row.rebate }}</template>
                  <template v-if="row.ecards_used"> · e卡 -{{ row.ecards_used }}</template>
                  <template v-if="row.shipping_fee"> · 运费 {{ row.is_cod ? '(到付)' : `+${row.shipping_fee}` }}</template>
                </span>
              </template>
            </el-table-column>
            <el-table-column label="最终价" width="110" align="right">
              <template #default="{ row }">
                <b class="m-mono">{{ fmtMoney(row.final_price) }}</b>
                <el-tooltip v-if="row.final_price_manual" content="手动填写"><el-icon style="color:var(--m-text2)"><Edit /></el-icon></el-tooltip>
              </template>
            </el-table-column>
            <el-table-column label="" width="110" align="right">
              <template #default="{ row }">
                <el-button link size="small" @click="openPurchase(row.record_type, row)">编辑</el-button>
                <el-button link size="small" type="danger" @click="delPurchase(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane :label="`价值记录 (${full.valuations.length})`" name="valuation">
          <div class="val-layout">
            <div style="flex:1.5;min-width:0">
              <div class="m-toolbar">
                <el-button type="primary" size="small" :icon="Plus" @click="openValuation()">添加价值记录</el-button>
                <span class="m-sub">确定物品在某时间的价值并备注原因，价值计算使用最新一条记录</span>
              </div>
              <el-table :data="full.valuations" size="small">
                <el-table-column label="日期" width="105">
                  <template #default="{ row }">{{ fmtDate(row.value_date) }}</template>
                </el-table-column>
                <el-table-column label="价值" width="110" align="right">
                  <template #default="{ row }"><b class="m-mono">{{ fmtMoney(row.value) }}</b></template>
                </el-table-column>
                <el-table-column label="变动原因" min-width="180">
                  <template #default="{ row }"><span class="m-sub">{{ row.notes || '—' }}</span></template>
                </el-table-column>
                <el-table-column label="" width="110" align="right">
                  <template #default="{ row }">
                    <el-button link size="small" @click="openValuation(row)">编辑</el-button>
                    <el-button link size="small" type="danger" @click="delValuation(row)">删除</el-button>
                  </template>
                </el-table-column>
              </el-table>
              <el-empty v-if="!full.valuations.length" description="还没有价值记录，价值将按购入价格计算" :image-size="60" />
            </div>
            <div class="m-card val-chart-box">
              <div class="m-title" style="font-size:14px;margin-bottom:4px"><el-icon><TrendCharts /></el-icon> 价值走势</div>
              <div :ref="setValChartRef" style="height:230px"></div>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane :label="`售出记录 (${full.sales.length})`" name="sale">
          <el-alert v-if="full.item.parent_item_id" type="info" :closable="false" style="margin-bottom:10px"
                    title="子物品不能单独售出：请记录主物品的售出，子物品会自动同步。" />
          <div class="m-toolbar" v-else>
            <el-button type="primary" size="small" :icon="Plus" @click="openSale()">记录售出</el-button>
            <span class="m-sub">最终价 = 成交价 − 抽成 − 运费（到付为 0）− 退款给对方；记录后物品自动变为售出</span>
          </div>
          <el-table :data="full.sales" size="small">
            <el-table-column label="日期" width="105"><template #default="{ row }">{{ fmtDate(row.sale_date) }}</template></el-table-column>
            <el-table-column prop="channel" label="渠道" width="100" />
            <el-table-column prop="account" label="账号" width="100" />
            <el-table-column label="对方信息" min-width="180" show-overflow-tooltip>
              <template #default="{ row }">
                <span>{{ row.buyer_info || '—' }}</span>
                <el-button v-if="row.buyer_info" link size="small" style="margin-left:6px"
                           @click="copyText(row.buyer_info)">复制</el-button>
              </template>
            </el-table-column>
            <el-table-column label="明细" min-width="200">
              <template #default="{ row }">
                <span class="m-sub">
                  成交 {{ fmtMoney(row.deal_price) }}
                  <template v-if="row.commission"> · 抽成 -{{ row.commission }}</template>
                  <template v-if="row.shipping_fee"> · 运费 {{ row.is_cod ? '(到付)' : `-${row.shipping_fee}` }}</template>
                  <template v-if="row.refunded_to_buyer"> · 退款 -{{ row.refunded_to_buyer }}</template>
                  <el-tag v-if="row.has_dispute" size="small" type="danger" style="margin-left:4px">纠纷</el-tag>
                </span>
              </template>
            </el-table-column>
            <el-table-column label="最终价" width="110" align="right">
              <template #default="{ row }"><b class="m-mono">{{ fmtMoney(row.final_price) }}</b></template>
            </el-table-column>
            <el-table-column label="" width="110" align="right">
              <template #default="{ row }">
                <el-button link size="small" @click="openSale(row)">编辑</el-button>
                <el-button link size="small" type="danger" @click="delSale(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane :label="`使用记录 (${full.usages.length})`" name="usage">
          <div class="m-toolbar">
            <el-button type="primary" size="small" :icon="Plus" @click="openUsage('use_count')">次数 +1</el-button>
            <el-button size="small" @click="openUsage('status_change')">状态变更记录</el-button>
            <span class="m-sub">每条记录含"记录日期"（实际操作时间）与"显示日期"（用户看到的时间），可修正</span>
          </div>
          <el-timeline style="padding-left:6px;margin-top:8px">
            <el-timeline-item v-for="u in full.usages" :key="u.id" :timestamp="`${u.display_date}`"
                              :type="u.action === 'status_change' ? 'primary' : 'success'">
              <template v-if="u.action === 'status_change'">
                状态：{{ STATUS[u.from_status]?.label || '—' }} → <b>{{ STATUS[u.to_status]?.label }}</b>
              </template>
              <template v-else>
                使用次数 <b>{{ u.count_delta > 0 ? `+${u.count_delta}` : u.count_delta }}</b>
                （当前 {{ full.item.use_count }} 次）
              </template>
              <span class="m-sub" style="margin-left:8px">记录于 {{ u.record_date }}</span>
              <span v-if="u.notes" class="m-sub"> · {{ u.notes }}</span>
              <el-button link size="small" type="danger" style="margin-left:8px" @click="delUsage(u)">删除</el-button>
            </el-timeline-item>
          </el-timeline>
          <el-empty v-if="!full.usages.length" description="暂无使用记录" :image-size="60" />
        </el-tab-pane>

        <el-tab-pane :label="`子物品 (${full.children.length})`" name="children">
          <div class="m-toolbar">
            <el-button type="primary" size="small" :icon="Plus"
                       @click="$router.push({ path: childNewRoute, query: { parent_id: id } })">新建子物品</el-button>
            <el-button size="small" @click="attachVisible = true">挂靠已有物品</el-button>
          </div>
          <el-table :data="full.children" size="small">
            <el-table-column label="物品" min-width="220">
              <template #default="{ row }">
                <div class="m-flex" style="cursor:pointer" @click="$router.push(`/items/${row.id}`)">
                  <img v-if="row.thumb_url" :src="row.thumb_url" class="m-thumb" style="width:36px;height:36px" />
                  <div v-else class="m-empty-pic" style="width:36px;height:36px"><el-icon><Box /></el-icon></div>
                  {{ row.name }}
                </div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="90"><template #default="{ row }"><StatusTag :status="row.status" /></template></el-table-column>
            <el-table-column label="售出来源" min-width="160">
              <template #default="{ row }">
                <el-tag v-if="row.sold_via_parent_id" size="small" type="warning">随主物品售出</el-tag>
                <span v-else class="m-sub">—</span>
              </template>
            </el-table-column>
            <el-table-column label="" width="90" align="right">
              <template #default="{ row }">
                <el-button link size="small" @click="detach(row)">解除挂靠</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </div>

    <!-- 购买/充值记录对话框 -->
    <el-dialog v-model="purVisible" :title="purForm.record_type === 'recharge' ? '充值记录' : '购买记录'" width="520px">
      <el-form :model="purForm" label-width="92px">
        <el-form-item v-if="purForm.record_type === 'recharge'" label="充值内容">
          <el-input v-model="purForm.title" placeholder="如：会员一年 / 50 元 Token" />
        </el-form-item>
        <el-form-item label="日期"><el-date-picker v-model="purForm.record_date" type="date" value-format="YYYY-MM-DD" style="width:100%" /></el-form-item>
        <el-form-item label="平台"><el-input v-model="purForm.platform" /></el-form-item>
        <el-form-item label="账号"><el-input v-model="purForm.account" placeholder="哪个号买的" /></el-form-item>
        <el-form-item label="价格"><el-input-number v-model="purForm.price" :min="0" :precision="2" style="width:100%" /></el-form-item>
        <el-form-item v-if="purForm.record_type === 'purchase'" label="优惠">
          <el-input-number v-model="purForm.discount" :min="0" :precision="2" style="width:100%" />
        </el-form-item>
        <el-form-item label="返利/红包"><el-input-number v-model="purForm.rebate" :min="0" :precision="2" style="width:100%" /></el-form-item>
        <el-form-item label="e卡抵扣"><el-input-number v-model="purForm.ecards_used" :min="0" :precision="2" style="width:100%" /></el-form-item>
        <el-form-item label="到付">
          <el-switch v-model="purForm.is_cod" />
        </el-form-item>
        <el-form-item label="运费"><el-input-number v-model="purForm.shipping_fee" :min="0" :precision="2" style="width:100%" /></el-form-item>
        <el-form-item label="最终价">
          <el-input-number v-model="purForm.final_price" :min="0" :precision="2" style="width:100%"
                           :placeholder="`留空自动计算（当前 ${autoFinal}）`" />
          <div class="m-sub">留空 = 自动计算；填写后以手动值为准</div>
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="purForm.notes" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="purVisible = false">取消</el-button>
        <el-button type="primary" @click="savePurchase">保存</el-button>
      </template>
    </el-dialog>

    <!-- 售出对话框 -->
    <el-dialog v-model="saleVisible" title="记录售出" width="540px">
      <el-form :model="saleForm" label-width="100px">
        <el-form-item label="售出日期"><el-date-picker v-model="saleForm.sale_date" type="date" value-format="YYYY-MM-DD" style="width:100%" /></el-form-item>
        <el-form-item label="平台渠道"><el-input v-model="saleForm.channel" placeholder="闲鱼 / 转转 / 朋友…" /></el-form-item>
        <el-form-item label="卖出账号"><el-input v-model="saleForm.account" /></el-form-item>
        <el-form-item label="对方信息">
          <el-input v-model="saleForm.buyer_info" type="textarea" :rows="3"
                    placeholder="姓名、电话、地址等快递信息整段粘贴即可，支持一键复制" />
        </el-form-item>
        <el-form-item label="成交价"><el-input-number v-model="saleForm.deal_price" :min="0" :precision="2" style="width:100%" /></el-form-item>
        <el-form-item label="到付">
          <el-switch v-model="saleForm.is_cod" />
          <span class="m-sub" style="margin-left:8px">到付时运费由对方承担，不计入最终价</span>
        </el-form-item>
        <el-form-item label="我方运费"><el-input-number v-model="saleForm.shipping_fee" :min="0" :precision="2" :disabled="saleForm.is_cod" style="width:100%" /></el-form-item>
        <el-form-item label="平台抽成"><el-input-number v-model="saleForm.commission" :min="0" :precision="2" style="width:100%" /></el-form-item>
        <el-form-item label="退款给对方"><el-input-number v-model="saleForm.refunded_to_buyer" :min="0" :precision="2" style="width:100%" /></el-form-item>
        <el-form-item label="有纠纷"><el-switch v-model="saleForm.has_dispute" /></el-form-item>
        <el-form-item label="最终价">
          <el-input-number v-model="saleForm.final_price" :min="0" :precision="2" style="width:100%"
                           :placeholder="`留空自动计算（当前 ${autoSaleFinal}）`" />
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="saleForm.notes" type="textarea" /></el-form-item>
      </el-form>
      <el-alert type="info" :closable="false" title="保存后物品状态将自动变为「售出」，子物品会同步。" style="margin-top:6px" />
      <template #footer>
        <el-button @click="saleVisible = false">取消</el-button>
        <el-button type="primary" @click="saveSale">保存</el-button>
      </template>
    </el-dialog>

    <!-- 使用记录对话框 -->
    <el-dialog v-model="usageVisible" title="使用记录" width="440px">
      <el-form :model="usageForm" label-width="100px">
        <el-form-item label="类型">
          <el-radio-group v-model="usageForm.action">
            <el-radio-button value="use_count">使用次数</el-radio-button>
            <el-radio-button value="status_change">状态变更</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="usageForm.action === 'use_count'" label="次数调整">
          <el-input-number v-model="usageForm.count_delta" style="width:100%" />
          <div class="m-sub">+1 表示用一次；负数用于修正</div>
        </el-form-item>
        <el-form-item v-else label="变为状态">
          <el-select v-model="usageForm.to_status" style="width:100%">
            <el-option v-for="s in STATUS_OPTIONS" :key="s.value" :value="s.value" :label="s.label" />
          </el-select>
        </el-form-item>
        <el-form-item label="显示日期">
          <el-date-picker v-model="usageForm.display_date" type="date" value-format="YYYY-MM-DD" style="width:100%" />
          <div class="m-sub">用户看到的日期，可与实际操作日期不同</div>
        </el-form-item>
        <el-form-item label="记录日期">
          <el-date-picker v-model="usageForm.record_date" type="date" value-format="YYYY-MM-DD" style="width:100%" />
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="usageForm.notes" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="usageVisible = false">取消</el-button>
        <el-button type="primary" @click="saveUsage">保存</el-button>
      </template>
    </el-dialog>

    <!-- 价值记录对话框 -->
    <el-dialog v-model="valVisible" :title="editingValId ? '编辑价值记录' : '添加价值记录'" width="440px">
      <el-form :model="valForm" label-width="90px">
        <el-form-item label="日期">
          <el-date-picker v-model="valForm.value_date" type="date" value-format="YYYY-MM-DD" style="width:100%" />
        </el-form-item>
        <el-form-item label="价值">
          <el-input-number v-model="valForm.value" :min="0" :precision="2" style="width:100%" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="valForm.notes" type="textarea" :rows="3"
                    placeholder="解释这次价值变动的原因（如：新款发布保值、屏幕磕碰贬值）" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="valVisible = false">取消</el-button>
        <el-button type="primary" @click="saveValuation">保存</el-button>
      </template>
    </el-dialog>

    <!-- 挂靠已有物品 -->
    <el-dialog v-model="attachVisible" title="挂靠已有物品为子物品" width="420px">
      <ItemPicker v-model="attachItemId" />
      <template #footer>
        <el-button @click="attachVisible = false">取消</el-button>
        <el-button type="primary" @click="attach">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft, Plus } from '@element-plus/icons-vue'
import * as echarts from 'echarts/core'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { api } from '../api'
import { useLoader } from '../composables/useLoader'
import {
  STATUS, STATUS_OPTIONS, PRICING, RENEW_CYCLE, VIRTUAL_TYPE, confirmBox, fmtDate,
  fmtMoney, todayLocal,
} from '../constants'
import StatusTag from '../components/StatusTag.vue'
import ImageUploader from '../components/ImageUploader.vue'
import ItemPicker from '../components/ItemPicker.vue'

// echarts 按需注册（价值走势折线图只用到这些模块）
echarts.use([LineChart, GridComponent, TooltipComponent, CanvasRenderer])

const route = useRoute()
const router = useRouter()
const id = computed(() => Number(route.params.id))
const full = ref(null)
const parentSold = computed(() => full.value?.parent?.status === 'sold')
const listRoute = computed(() => (full.value?.item.item_type === 'virtual' ? '/virtual' : '/items'))
const listLabel = computed(() => (full.value?.item.item_type === 'virtual' ? '虚拟物品列表' : '物品列表'))
const isRecharge = computed(() => ['monthly', 'yearly', 'onetime'].includes(full.value?.item.virtual_type))
const isOnetime = computed(() => full.value?.item.virtual_type === 'onetime')
const childNewRoute = computed(() =>
  full.value?.item.item_type === 'virtual' ? '/virtual/new' : '/items/new')
const remindText = computed(() => {
  const days = full.value?.value.next_renewal_days
  if (days == null) return ''
  const pre = isOnetime.value ? '到期' : '续费'
  return days < 0 ? `已过期 ${-days} 天` : `${days} 天后${pre}`
})
const remindTagType = computed(() => {
  const days = full.value?.value.next_renewal_days
  if (days == null) return 'info'
  return days < 0 || days <= 7 ? 'danger' : days <= 30 ? 'warning' : 'success'
})

const purVisible = ref(false)
const purForm = ref({})
const editingPurId = ref(null)
const saleVisible = ref(false)
const saleForm = ref({})
const editingSaleId = ref(null)
const usageVisible = ref(false)
const usageForm = ref({})
const attachVisible = ref(false)
const attachItemId = ref(null)

// ---- 价值记录 ----
const activeTab = ref('purchase')
const valVisible = ref(false)
const valForm = ref({})
const editingValId = ref(null)
let valChart = null
let valEl = null
function setValChartRef(el) { valEl = el }

async function onTabChange(name) {
  if (name !== 'valuation') return
  await nextTick()
  if (!valChart && valEl) {
    valChart = echarts.init(valEl)
    updateValChart()
  } else if (valChart) {
    valChart.resize()
    updateValChart()
  }
}

function updateValChart() {
  if (!valChart || !full.value) return
  const data = [...full.value.valuations]
    .sort((a, b) => (a.value_date || '').localeCompare(b.value_date || ''))
  valChart.setOption({
    tooltip: { trigger: 'axis', valueFormatter: (v) => fmtMoney(v) },
    grid: { left: 8, right: 14, top: 22, bottom: 4, containLabel: true },
    xAxis: { type: 'category', boundaryGap: false, data: data.map((r) => r.value_date) },
    yAxis: { type: 'value', axisLabel: { formatter: (v) => `¥${v}` }, splitLine: { lineStyle: { opacity: 0.3 } } },
    series: [{
      type: 'line', smooth: true, symbolSize: 7,
      data: data.map((r) => r.value),
      itemStyle: { color: '#4F6EF2' },
      lineStyle: { width: 2.5 },
      areaStyle: { opacity: 0.12 },
    }],
  }, { notMerge: true })
}

function openValuation(row) {
  editingValId.value = row?.id ?? null
  valForm.value = row
    ? { value_date: row.value_date, value: row.value, notes: row.notes }
    : { value_date: todayLocal(), value: null, notes: '' }
  valVisible.value = true
}

async function saveValuation() {
  if (valForm.value.value == null) return ElMessage.warning('请填写价值')
  if (editingValId.value) await api.updateValuation(editingValId.value, valForm.value)
  else await api.addValuation(id.value, valForm.value)
  ElMessage.success('已保存')
  valVisible.value = false
  await load()
  updateValChart()
}

async function delValuation(row) {
  if (!await confirmBox('删除这条价值记录？价值计算将回退到之前的基准。', '确认')) return
  await api.deleteValuation(row.id)
  await load()
  updateValChart()
}

const autoFinal = computed(() => {
  const f = purForm.value
  return (f.price || 0) - (f.discount || 0) - (f.rebate || 0) - (f.ecards_used || 0) + (f.shipping_fee || 0)
})
const autoSaleFinal = computed(() => {
  const f = saleForm.value
  return (f.deal_price || 0) - (f.commission || 0) - (f.is_cod ? 0 : f.shipping_fee || 0) - (f.refunded_to_buyer || 0)
})
const warrantyStyle = computed(() => {
  const w = full.value?.item.warranty_end
  if (!w) return ''
  const days = (new Date(w) - new Date()) / 86400000
  if (days < 0) return 'color:var(--m-text2)'
  if (days < 90) return 'color:var(--el-color-warning);font-weight:600'
  return 'color:var(--el-color-success)'
})

// 详情加载：序号守卫防止快速切换物品时旧响应覆盖新物品；404 时跳回列表（S5）
const { run: runLoad } = useLoader({
  fetch: () => api.getItemFull(id.value),
  apply: (data) => { full.value = data },
  onError: (e) => {
    if (e?.response?.status === 404) {
      router.replace(listRoute.value)
    }
  },
})

function load() {
  return runLoad()
}

async function reloadProofs() {
  await load()
}

function quickStatus(status) {
  confirmBox(`将状态改为「${STATUS[status].label}」？`, '状态变更')
    .then(async (ok) => {
      if (!ok) return
      await api.setStatus(id.value, { status })
      ElMessage.success('已变更')
      load()
    })
}

function openPurchase(type, row) {
  editingPurId.value = row?.id ?? null
  purForm.value = row ? {
    record_type: row.record_type, title: row.title, record_date: row.record_date,
    platform: row.platform, account: row.account, price: row.price,
    discount: row.discount, rebate: row.rebate, ecards_used: row.ecards_used,
    is_cod: row.is_cod, shipping_fee: row.shipping_fee,
    final_price: row.final_price_manual ? row.final_price : null, notes: row.notes,
  } : {
    record_type: type, title: '', record_date: todayLocal(),
    platform: '', account: '', price: 0, discount: 0, rebate: 0, ecards_used: 0,
    is_cod: false, shipping_fee: 0, final_price: null, notes: '',
  }
  purVisible.value = true
}

async function savePurchase() {
  const f = { ...purForm.value }
  if (f.final_price === undefined || f.final_price === null) delete f.final_price
  if (editingPurId.value) await api.updatePurchase(editingPurId.value, f)
  else await api.addPurchase(id.value, f)
  ElMessage.success('已保存')
  purVisible.value = false
  load()
}

async function delPurchase(row) {
  if (!await confirmBox('删除这条记录？', '确认')) return
  await api.deletePurchase(row.id)
  load()
}

function openSale(row) {
  editingSaleId.value = row?.id ?? null
  saleForm.value = row ? {
    sale_date: row.sale_date, channel: row.channel, account: row.account,
    buyer_info: row.buyer_info, deal_price: row.deal_price, is_cod: row.is_cod,
    shipping_fee: row.shipping_fee, commission: row.commission,
    refunded_to_buyer: row.refunded_to_buyer, has_dispute: row.has_dispute,
    final_price: row.final_price_manual ? row.final_price : null, notes: row.notes,
  } : {
    sale_date: todayLocal(), channel: '', account: '',
    buyer_info: '', deal_price: 0, is_cod: false, shipping_fee: 0, commission: 0,
    refunded_to_buyer: 0, has_dispute: false, final_price: null, notes: '',
  }
  saleVisible.value = true
}

async function saveSale() {
  const f = { ...saleForm.value }
  if (f.final_price === undefined || f.final_price === null) delete f.final_price
  if (editingSaleId.value) await api.updateSale(editingSaleId.value, f)
  else await api.addSale(id.value, f)
  ElMessage.success('已保存，状态已同步')
  saleVisible.value = false
  load()
}

async function delSale(row) {
  if (!await confirmBox('删除这条售出记录？（不会自动恢复物品状态，可手动改回）', '确认')) return
  await api.deleteSale(row.id)
  load()
}

function openUsage(action) {
  usageForm.value = {
    action, count_delta: 1, to_status: null,
    display_date: todayLocal(), record_date: todayLocal(), notes: '',
  }
  usageVisible.value = true
}

async function saveUsage() {
  await api.addUsage(id.value, usageForm.value)
  ElMessage.success('已记录')
  usageVisible.value = false
  load()
}

async function delUsage(u) {
  if (!await confirmBox('删除这条使用记录？次数会同步回退。', '确认')) return
  await api.deleteUsage(u.id)
  load()
}

async function attach() {
  if (!attachItemId.value) return
  await api.moveItem(attachItemId.value, id.value)
  ElMessage.success('已挂靠为子物品')
  attachVisible.value = false
  load()
}

async function detach(row) {
  await api.moveItem(row.id, null)
  ElMessage.success('已解除挂靠')
  load()
}

async function del() {
  if (!await confirmBox('删除该物品（含全部子物品与记录）？相关图片将进入图库待清理。', '警告', { type: 'warning' })) return
  await api.deleteItem(id.value)
  ElMessage.success('已删除')
  router.push(listRoute.value)
}

async function copyText(text) {
  // HTTP 局域网部署（非安全上下文）下 navigator.clipboard 不存在，回退 execCommand
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text)
    } else {
      const ta = document.createElement('textarea')
      ta.value = text
      ta.style.position = 'fixed'
      ta.style.opacity = '0'
      document.body.appendChild(ta)
      ta.select()
      document.execCommand('copy')
      ta.remove()
    }
    ElMessage.success('已复制')
  } catch {
    ElMessage.warning('复制失败，请手动选择复制')
  }
}

watch(id, load)
onMounted(() => { load() })
onBeforeUnmount(() => { valChart?.dispose() })
</script>

<style scoped>
.val-box { flex: 1; min-width: 120px; background: var(--m-bg); border-radius: 10px; padding: 12px 14px; }
.val-num { font-size: 18px; font-weight: 700; margin-top: 2px; font-variant-numeric: tabular-nums; }
.detail-grid { grid-template-columns: minmax(280px, 380px) 1fr !important; }
.val-layout { display: flex; gap: 16px; align-items: stretch; }
.val-chart-box { flex: 1; min-width: 240px; padding: 10px 12px; align-self: flex-start; }
@media (max-width: 860px) {
  .detail-grid { grid-template-columns: 1fr !important; }
  .val-layout { flex-direction: column; }
}
</style>
