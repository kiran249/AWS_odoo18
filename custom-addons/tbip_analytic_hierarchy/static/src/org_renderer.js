import { Component, onWillStart, onWillUnmount, useEffect, useRef, useState } from '@odoo/owl';
import { useViewCompiler } from '@web/views/view_compiler';
import { KanbanCompiler } from '@web/views/kanban/kanban_compiler';
import { renderToString } from '@web/core/utils/render';
import { getFormattedValue } from '@web/views/utils';
import { ensureHighchartsLoaded } from './highcharts_loader';
import { ISOLATED_ROOT_ID } from './org_model';

// Odoo's standard 12-slot kanban/tag color palette (index 0 = "no color").
// Used to render a real, visible background color per node instead of
// relying on the o_kanban_color_X CSS classes, which in some Odoo versions
// only render a thin accent bar rather than filling the whole box.
const KANBAN_COLORS = [
    '#E0E0E0', '#F06050', '#F4A460', '#F7CD1F', '#6CC1ED', '#814968',
    '#EB7E7F', '#2C8397', '#475577', '#D6145F', '#30C381', '#9365B8',
];

const MAX_NOTICES = 3;
const clamp = (value, min, max) => Math.max(min, Math.min(value, max));

export class OrgRenderer extends Component {
    static template = 'tbip_analytic_hierarchy.OrgRenderer';
    static Compiler = KanbanCompiler;
    static props = {
        model: Object,
        archInfo: Object,
        templates: { type: Object, optional: true },
    };

    setup() {
        this.containerRef = useRef('chart');
        this.chart = null;
        this.highcharts = null;

        const { templates = {}, inverted, nodeWidth, nodeHeight, padding } = this.props.archInfo;
        this.nodeWidth = nodeWidth;
        this.nodeHeight = nodeHeight;
        this.padding = padding;

        this.state = useState({
            inverted,
            hideIsolatedNodes: false,
            hideDimmedNodes: false,
            selectedNodeId: null,
        });

        this.compiledTemplates = useViewCompiler(this.constructor.Compiler, templates);
        this.cardTemplate = this.compiledTemplates['org-box'] || Object.values(templates)[0];
        this._prepareCardTemplate();

        onWillStart(async () => {
            this.highcharts = await ensureHighchartsLoaded();
        });

        onWillUnmount(() => {
            this.chart?.destroy();
            this.chart = null;
        });

        // useEffect already runs once after mount, so there is no separate
        // onMounted render (that used to build the whole chart twice).
        useEffect(
            () => this._renderChart(),
            () => [
                this.props.model.data,
                this.state.inverted,
                this.state.hideDimmedNodes,
                this.state.hideIsolatedNodes,
                this.state.selectedNodeId,
            ]
        );
    }

    // ---------- Toolbar ----------

    openRecord() {
        this._openRecordForm(this.state.selectedNodeId);
    }

    collapseSelected() {
        this.props.model.collapse?.(this.state.selectedNodeId);
    }

    get canCollapseSelected() {
        const id = this.state.selectedNodeId;
        return !!id && !!this.props.model.isExpanded?.(id);
    }

    get selectedNodeName() {
        const node = this.state.selectedNodeId && this.getNodeById(this.state.selectedNodeId);
        return node ? node.name : '';
    }

    get notices() {
        const notices = this.props.model.data.notices || [];
        if (notices.length <= MAX_NOTICES) return notices;
        // keep the mode explanation + the most recent ones
        return [notices[0], ...notices.slice(-(MAX_NOTICES - 1))];
    }

    toggleDimmedNodes() {
        this.state.hideDimmedNodes = !this.state.hideDimmedNodes;
    }

    toggleIsolatedNodes() {
        this.state.hideIsolatedNodes = !this.state.hideIsolatedNodes;
    }

    toggleOrientation() {
        this.state.inverted = !this.state.inverted;
    }

    // ---------- Helpers ----------

    _onNodeClick(nodeId) {
        const model = this.props.model;
        if (model.hasUnloadedChildren?.(nodeId)) {
            // Lazy mode: clicking a "+" node selects it and loads its children.
            this.state.selectedNodeId = nodeId;
            model.expand(nodeId);
            return;
        }
        this._selectNode(nodeId);
    }

    _selectNode(nodeId) {
        if (this.state.selectedNodeId !== nodeId) {
            this.state.selectedNodeId = nodeId || null;
            return;
        }
        this.state.selectedNodeId = null;
        this.state.hideDimmedNodes = false;
    }

    /** Ancestors + descendants of nodeId, using adjacency maps (linear time). */
    _getRelated(nodeId) {
        if (!nodeId) return new Set();

        const links = this.props.model.data.nonIsolatedLinks || [];
        const up = new Map();
        const down = new Map();
        for (const [from, to] of links) {
            if (!down.has(from)) down.set(from, []);
            down.get(from).push(to);
            if (!up.has(to)) up.set(to, []);
            up.get(to).push(from);
        }

        const result = new Set([nodeId]);
        for (const adjacency of [up, down]) {
            const stack = [nodeId];
            while (stack.length) {
                const id = stack.pop();
                for (const next of adjacency.get(id) || []) {
                    if (!result.has(next)) {
                        result.add(next);
                        stack.push(next);
                    }
                }
            }
        }
        return result;
    }

    _getRenderingContext(record) {
        return {
            context: this.props.model.config.context,
            JSON,
            luxon,
            record,
            kanbanColors: KANBAN_COLORS,
            getKanbanColor: (index) => KANBAN_COLORS[index] || KANBAN_COLORS[0],
            __comp__: Object.assign(Object.create(this), {
                this: this,
                props: { ...this.props, record },
                getFormattedValue: this.getFormattedValue,
            }),
            __record__: record,
        };
    }

    getNodeById(nodeId) {
        return this.props.model.data.nodesById[nodeId];
    }

    getFormattedValue(fieldId) {
        const { archInfo, record } = this.props;
        const fieldInfo = archInfo.fieldNodes[fieldId];
        return getFormattedValue(record, fieldInfo.name, fieldInfo);
    }

    removeIntermediateLinks(links) {
        const adjacency = new Map();
        for (const [from, to] of links) {
            if (!adjacency.has(from)) adjacency.set(from, new Set());
            adjacency.get(from).add(to);
        }

        const result = [];
        for (const [from, to] of links) {
            const children = adjacency.get(from) || new Set();
            let isIntermediate = false;
            for (const mid of children) {
                if (adjacency.get(mid)?.has(to)) {
                    isIntermediate = true;
                    break;
                }
            }
            if (!isIntermediate) {
                result.push([from, to]);
            }
        }
        return result;
    }

    _prepareCardTemplate() {
        if (!this.cardTemplate) {
            this.renderCardHtml = null;
            return;
        }
        this.renderCardHtml = (node) => renderToString(this.cardTemplate, this._getRenderingContext(node.values));
    }

    _openRecordForm(resId) {
        if (resId) {
            this.env.services.action.switchView('form', { resId });
        }
    }

    _escapeHTML(text) {
        if (!text) return '';
        return String(text)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    /**
     * Compute the chart size BEFORE creating the chart. Previously the size
     * was set in the `load` event and followed by a `reflow()`, which made
     * Highcharts lay out every node a second time.
     */
    _computeChartSize(nodes, links, isVertical) {
        const parentsOf = new Map();
        for (const [from, to] of links) {
            if (from === to) continue;
            if (!parentsOf.has(to)) parentsOf.set(to, []);
            parentsOf.get(to).push(from);
        }
        const levelOf = new Map();
        const getLevel = (id, guard = new Set()) => {
            if (levelOf.has(id)) return levelOf.get(id);
            if (guard.has(id)) return 0; // cycle protection
            guard.add(id);
            let level = 0;
            for (const parentId of parentsOf.get(id) || []) {
                level = Math.max(level, getLevel(parentId, guard) + 1);
            }
            levelOf.set(id, level);
            return level;
        };
        const levelCounts = {};
        for (const node of nodes) {
            const level = getLevel(node.id);
            levelCounts[level] = (levelCounts[level] || 0) + 1;
        }
        const depth = Object.keys(levelCounts).length || 1;
        const maxBreadth = Math.max(1, ...Object.values(levelCounts));

        const baseWidth = isVertical ? maxBreadth : depth;
        const baseHeight = isVertical ? depth : maxBreadth;
        const chartWidth = clamp(baseWidth * (this.nodeWidth + this.padding), 200, 48000);
        const chartHeight = clamp(baseHeight * (this.nodeHeight + this.padding), 200, 48000);
        return { chartWidth, chartHeight };
    }

    _buildHighchartsNodes(nodes, relatedIds = new Set(), selectedId = null) {
        const hasImageField = !!this.props.archInfo.imageFieldName;
        const resModel = this.props.model.resModel;
        const imageField = this.props.model.imageField;
        const highlightMode = !!selectedId;

        return nodes.map((n) => {
            const isRelated = relatedIds.has(n.id);
            const isSelected = n.id === selectedId;
            const isDimmed = highlightMode && !isRelated;
            const status = isSelected ? 'selected' : isRelated ? 'related' : isDimmed ? 'dimmed' : 'normal';

            const point = {
                id: n.id,
                name: n.name,
                tooltip: n.tooltip,
                height: this.nodeHeight,
                status,
                isSelected,
                isRelated,
                isDimmed,
                childCount: n.childCount || 0,
                expandable: !!n.expandable,
                expanded: !!n.expanded,
                values: n.values,
            };

            if (hasImageField) {
                point.image = `/web/image/${resModel}/${n.id}/${imageField}`;
            }
            if (this.renderCardHtml) {
                point.cardHtml = this.renderCardHtml(n);
            }
            return point;
        });
    }

    _buildHighchartsSeries(data, relatedIds = new Set()) {
        return data.map(([from, to]) => ({
            from,
            to,
            color:
                from === to || from === ISOLATED_ROOT_ID
                    ? 'transparent'
                    : relatedIds.has(from) && relatedIds.has(to)
                    ? '#3b82f6'
                    : 'rgba(0, 0, 0, 0.15)',
        }));
    }

    /** Highlight the selected node and its links (only runs when a node is selected). */
    selectNodeAndLinks(chart, nodeId, relatedIds) {
        const series = chart?.series?.[0];
        if (!series || !nodeId) return;

        const node = series.nodes.find((n) => n.id === nodeId);
        if (!node) return;
        node.select(true, false);

        for (const p of series.points) {
            if (!p.isNode && p.graphic && p.from !== p.to) {
                const related = relatedIds.has(p.from) && relatedIds.has(p.to);
                p.graphic.addClass(related ? 'highcharts-path-highlight' : 'highcharts-path-dimmed');
            }
        }
    }

    get relatedIds() {
        return this._getRelated(this.state.selectedNodeId);
    }

    get nodes() {
        let result = this.props.model.data.nodes || [];
        if (this.state.hideIsolatedNodes) {
            result = result.filter((n) => !n.isolated);
        }
        if (this.state.hideDimmedNodes && this.state.selectedNodeId) {
            const relatedIds = this.relatedIds;
            result = result.filter((n) => relatedIds.has(n.id));
        }
        return result;
    }

    /** Links between visible nodes; any visible node left without a link gets a self-link. */
    _linksFor(nodes) {
        const visible = new Set(nodes.map((n) => n.id));
        let result = (this.props.model.data.nonIsolatedLinks || []).filter(
            ([from, to]) => visible.has(from) && visible.has(to)
        );
        result = this.removeIntermediateLinks(result);

        const linked = new Set();
        for (const [from, to] of result) {
            linked.add(from);
            linked.add(to);
        }
        for (const id of visible) {
            if (!linked.has(id)) result.push([id, id]);
        }
        return result;
    }

    // ---------- Main render ----------

    _renderChart() {
        if (!this.highcharts) return;

        const el = this.containerRef.el;
        if (!el) return;

        this.chart?.destroy();
        this.chart = null;

        const nodes = this.nodes;
        if (!nodes.length) {
            el.innerHTML = '';
            return;
        }
        const links = this._linksFor(nodes);

        const isVerticalView = this.state.inverted;
        const Highcharts = this.highcharts;
        const renderer = this;
        const selectedId = this.state.selectedNodeId;
        const relatedIds = this._getRelated(selectedId);
        const seriesData = this._buildHighchartsSeries(links, relatedIds);
        const highNodes = this._buildHighchartsNodes(nodes, relatedIds, selectedId);
        const escapeHTML = (txt) => this._escapeHTML(txt);

        const { chartWidth, chartHeight } = this._computeChartSize(nodes, links, isVerticalView);
        el.style.width = `${chartWidth}px`;
        el.style.height = `${chartHeight}px`;

        this.chart = Highcharts.chart(el, {
            chart: {
                inverted: isVerticalView,
                animation: false,
                backgroundColor: 'transparent',
                width: chartWidth,
                height: chartHeight,
                events: {
                    render: function () {
                        if (selectedId) {
                            renderer.selectNodeAndLinks(this, selectedId, relatedIds);
                        }
                    },
                },
            },
            title: { text: '' },
            credits: { enabled: false },

            tooltip: {
                outside: true,
                useHTML: true,
                style: { zIndex: 9999 },
                formatter: function () {
                    const p = this.point;
                    if (!p.isNode && p.from === p.to) return false;
                    const label = p.isNode
                        ? p.tooltip || p.name
                        : `${p.fromNode.name} → ${p.toNode.name}`;
                    return `<div class="o_org_tooltip">${escapeHTML(label || '')}</div>`;
                },
            },

            series: [
                {
                    type: 'organization',
                    states: {
                        select: { color: '#ffcccc', borderColor: '#ff0000', lineWidth: 2 },
                    },
                    data: seriesData,
                    nodes: highNodes,
                    nodeWidth: isVerticalView ? this.nodeHeight : this.nodeWidth,
                    borderColor: '#999999',
                    borderWidth: 1,
                    colorByPoint: false,
                    color: 'white',
                    dataLabels: {
                        useHTML: true,
                        padding: 0,
                        align: 'center',
                        verticalAlign: 'middle',
                        borderWidth: 0,
                        nodeFormatter: function () {
                            const point = this.point;
                            const extraClass = `o_org_node--${point.status}`;

                            let badge = '';
                            if (point.childCount) {
                                const sign = point.expanded ? '−' : '+';
                                const cls = point.expanded ? 'o_org_node_badge--expanded' : '';
                                badge = `<span class="o_org_node_badge ${cls}" title="Children">${sign} ${point.childCount}</span>`;
                            }

                            if (point.cardHtml) {
                                return `<div class="o_org_node_inner ${extraClass}">${point.cardHtml}${badge}</div>`;
                            }

                            const name = escapeHTML(point.name || '');
                            const imgHtml = point.image
                                ? `<div class="o_org_node_img_wrap"><img src="${point.image}" alt="${name}" class="o_org_node_img" loading="lazy"/></div>`
                                : '';

                            return `
                                <div class="o_org_node_inner ${extraClass}">
                                    ${imgHtml}
                                    <div class="o_org_node_title">${name}</div>
                                    ${badge}
                                </div>
                            `;
                        },
                        style: { textOutline: 'none' },
                    },
                },
            ],

            plotOptions: {
                series: {
                    animation: false,
                    linkOpacity: 0.7,
                    cursor: 'pointer',
                    nodeWidth: isVerticalView ? this.nodeHeight : this.nodeWidth,
                    nodePadding: this.padding,
                    point: {
                        events: {
                            click: function () {
                                if (this.isNode) {
                                    renderer._onNodeClick(this.id);
                                }
                            },
                        },
                    },
                },
            },
        });
    }
}