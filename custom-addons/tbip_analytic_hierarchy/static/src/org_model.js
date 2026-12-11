import { Model } from '@web/model/model';
import { Domain } from '@web/core/domain';

const DEFAULT_CONFIG = { isMonoRecord: false, isRoot: true };

// Highcharts' organization layout is roughly O(n²): ~1.5s for 400 nodes,
// ~17s for 2,000, ~2 min for 5,000. Above this many records we switch to
// lazy mode: load only the top level and fetch children when a node is
// clicked, so the chart never has to lay out thousands of nodes at once.
export const FULL_LOAD_LIMIT = 500;
// Max nodes fetched for the top level / for one expanded node in lazy mode.
export const ROOT_LIMIT = 300;
export const CHILD_LIMIT = 300;
// Hard cap when the parent field is not a many2one (lazy mode impossible).
export const HARD_LIMIT = 1500;

// Kept for compatibility with the renderer's filters; no node uses this id.
export const ISOLATED_ROOT_ID = '__org_isolated_root__';

export class OrgModel extends Model {
    setup(params, services) {
        super.setup(params, services);

        const { resModel, archInfo, fields = {}, config = {} } = params;

        this.orm = services.orm;
        this.resModel = resModel;
        this.archInfo = archInfo;
        this.fieldsInfo = fields;

        this.parentField = archInfo.parentFieldName;
        this.titleField = archInfo.titleFieldName || 'name';
        this.tooltipField = archInfo.toolTipFieldName;
        this.imageField = archInfo.imageFieldName;
        this.parentFieldType = this.parentField ? this.fieldsInfo[this.parentField]?.type : undefined;

        this.config = { ...DEFAULT_CONFIG, ...config, isRoot: true };
        this._resetState();
        this.data = this._emptyData();
    }

    _resetState() {
        this.lazy = false;
        this.totalCount = 0;
        this.records = new Map(); // id -> raw record
        this.childCount = new Map(); // id -> number of children inside the domain
        this.expanded = new Set(); // ids whose children are loaded
        this.pending = new Set(); // ids currently being expanded
        this.notices = [];
    }

    _emptyData() {
        return {
            nodes: [],
            nodesById: Object.create(null),
            nonIsolatedLinks: [],
            isolatedLinks: [],
            links: [],
            records: [],
            hasIsolated: false,
            lazy: false,
            totalCount: 0,
            loadedCount: 0,
            notices: [],
        };
    }

    _getNextConfig(currentConfig, params) {
        const { domain, context } = params;
        return {
            ...currentConfig,
            ...(domain !== undefined ? { domain: domain || [] } : {}),
            ...(context !== undefined ? { context: context || {} } : {}),
        };
    }

    async load(params = {}) {
        this.config = this._getNextConfig(this.config, params);
        await this._loadRecords();
        this.notify(); // re-render after search change
    }

    async reload(extra = {}) {
        const merged = {
            domain: 'domain' in extra ? extra.domain : this.config.domain,
            context: 'context' in extra ? extra.context : this.config.context,
        };
        await this.load(merged);
    }

    // ------------------------------------------------------------------
    // Helpers
    // ------------------------------------------------------------------

    /**
     * Normalize relational field values to an array of IDs:
     * - many2one: [id, display] / id -> [id]
     * - one2many/many2many: [ids] or [[id, display], ...]
     */
    _extractIds(value, type) {
        if (!value) return [];

        if (type === 'many2one') {
            if (Array.isArray(value)) return value[0] ? [value[0]] : [];
            if (typeof value === 'number') return [value];
            return [];
        }

        if (!Array.isArray(value)) return [];
        return value.reduce((ids, item) => {
            if (Array.isArray(item) && item[0]) ids.push(item[0]);
            else if (typeof item === 'number') ids.push(item);
            return ids;
        }, []);
    }

    get _fields() {
        return Array.from(this.archInfo.fieldsToFetch);
    }

    _readKwargs(extra = {}) {
        const kwargs = { context: this.config.context || {}, ...extra };
        if (this.archInfo.defaultOrder) {
            kwargs.order = this.archInfo.defaultOrder;
        }
        return kwargs;
    }

    _addRecords(records) {
        for (const rec of records) {
            this.records.set(rec.id, rec);
        }
    }

    // ------------------------------------------------------------------
    // Loading
    // ------------------------------------------------------------------

    async _loadRecords() {
        const { domain = [], context = {} } = this.config;
        this._resetState();

        this.totalCount = await this.orm.searchCount(this.resModel, domain, { context });
        const canLazy = this.parentFieldType === 'many2one';
        this.lazy = canLazy && this.totalCount > FULL_LOAD_LIMIT;

        if (!this.lazy) {
            const kwargs = this._readKwargs();
            if (!canLazy && this.totalCount > HARD_LIMIT) {
                kwargs.limit = HARD_LIMIT;
                this.notices.push(
                    `Only the first ${HARD_LIMIT} of ${this.totalCount} records are shown. Use the search to narrow the chart.`
                );
            }
            const records = await this.orm.searchRead(this.resModel, domain, this._fields, kwargs);
            this._addRecords(records);
        } else {
            await this._loadRoots(domain, context);
        }

        this._buildGraph();
    }

    /**
     * Lazy mode: load only the "roots" of the current domain, i.e. records
     * whose parent is empty or is not itself part of the domain (so a search
     * on a deep account still shows that account), plus how many children
     * each record has inside the domain.
     */
    async _loadRoots(domain, context) {
        const pf = this.parentField;

        // One read_group gives the child count of every parent in the domain.
        const groups = await this.orm.readGroup(this.resModel, domain, [pf], [pf], {
            context,
            lazy: true,
        });
        const counts = new Map();
        for (const g of groups) {
            const value = g[pf];
            const parentId = Array.isArray(value) ? value[0] : value;
            if (parentId) {
                counts.set(parentId, g[`${pf}_count`] ?? g.__count ?? 0);
            }
        }

        // Which of those parents are themselves inside the domain?
        let parentsInDomain = [];
        if (counts.size) {
            parentsInDomain = await this.orm.search(
                this.resModel,
                Domain.and([domain, [['id', 'in', [...counts.keys()]]]]).toList(),
                { context }
            );
        }
        const inDomain = new Set(parentsInDomain);
        for (const [id, count] of counts) {
            if (inDomain.has(id)) this.childCount.set(id, count);
        }

        const rootDomain = Domain.and([
            domain,
            ['|', [pf, '=', false], [pf, 'not in', parentsInDomain]],
        ]).toList();
        const roots = await this.orm.searchRead(
            this.resModel,
            rootDomain,
            this._fields,
            this._readKwargs({ limit: ROOT_LIMIT })
        );
        this._addRecords(roots);

        this.notices.push(
            `${this.totalCount.toLocaleString()} records: showing the top level only. Click a node marked + to load its children.`
        );
        if (roots.length >= ROOT_LIMIT) {
            this.notices.push(
                `Only the first ${ROOT_LIMIT} top-level records are shown. Use the search to narrow the chart.`
            );
        }
    }

    hasUnloadedChildren(id) {
        return this.lazy && (this.childCount.get(id) || 0) > 0 && !this.expanded.has(id);
    }

    isExpanded(id) {
        return this.lazy && this.expanded.has(id);
    }

    async expand(id) {
        if (!this.hasUnloadedChildren(id) || this.pending.has(id)) return;
        this.pending.add(id);
        try {
            const { domain = [] } = this.config;
            const children = await this.orm.searchRead(
                this.resModel,
                Domain.and([domain, [[this.parentField, '=', id]]]).toList(),
                this._fields,
                this._readKwargs({ limit: CHILD_LIMIT })
            );
            this._addRecords(children);
            this.expanded.add(id);
            const total = this.childCount.get(id) || 0;
            if (total > children.length) {
                const name = this.records.get(id)?.[this.titleField] || id;
                this.notices.push(
                    `"${name}": showing ${children.length} of ${total} children. Use the search to narrow the chart.`
                );
            }
        } finally {
            this.pending.delete(id);
        }
        this._buildGraph();
        this.notify();
    }

    collapse(id) {
        if (!this.isExpanded(id)) return;
        // Drop every loaded descendant of `id`.
        const childrenOf = new Map();
        for (const rec of this.records.values()) {
            for (const parentId of this._extractIds(rec[this.parentField], this.parentFieldType)) {
                if (!childrenOf.has(parentId)) childrenOf.set(parentId, []);
                childrenOf.get(parentId).push(rec.id);
            }
        }
        const stack = [...(childrenOf.get(id) || [])];
        while (stack.length) {
            const childId = stack.pop();
            this.records.delete(childId);
            this.expanded.delete(childId);
            stack.push(...(childrenOf.get(childId) || []));
        }
        this.expanded.delete(id);
        this._buildGraph();
        this.notify();
    }

    // ------------------------------------------------------------------
    // Graph
    // ------------------------------------------------------------------

    _buildGraph() {
        const records = [...this.records.values()];

        const nodes = Object.create(null);
        for (const rec of records) {
            nodes[rec.id] = {
                id: rec.id,
                name: rec[this.titleField],
                tooltip: rec[this.tooltipField],
                image: rec[this.imageField],
                values: { fields: this.fieldsInfo, data: rec },
                childCount: this.lazy ? this.childCount.get(rec.id) || 0 : 0,
                expandable: this.hasUnloadedChildren(rec.id),
                expanded: this.isExpanded(rec.id),
            };
        }

        const nonIsolatedLinks = [];
        const linkedIds = new Set();
        const seen = new Set();
        if (this.parentField && this.parentFieldType) {
            for (const rec of records) {
                const parentIds = this._extractIds(rec[this.parentField], this.parentFieldType);
                for (const parentId of parentIds) {
                    const key = `${parentId}-${rec.id}`;
                    if (nodes[parentId] && parentId !== rec.id && !seen.has(key)) {
                        seen.add(key);
                        nonIsolatedLinks.push([parentId, rec.id]); // parent -> child
                        linkedIds.add(parentId);
                        linkedIds.add(rec.id);
                    }
                }
            }
        }

        // Nodes without any loaded link are drawn through a (transparent)
        // self-link. They are only "isolated" if they truly have no children.
        const isolatedLinks = [];
        for (const node of Object.values(nodes)) {
            if (!linkedIds.has(node.id)) {
                isolatedLinks.push([node.id, node.id]);
                node.isolated = node.childCount === 0;
            }
        }

        this.data = {
            nodes: Object.values(nodes),
            nodesById: nodes,
            nonIsolatedLinks,
            isolatedLinks,
            links: [...nonIsolatedLinks, ...isolatedLinks],
            records,
            hasIsolated: Object.values(nodes).some((n) => n.isolated),
            lazy: this.lazy,
            totalCount: this.totalCount,
            loadedCount: records.length,
            notices: [...this.notices],
        };
    }
}