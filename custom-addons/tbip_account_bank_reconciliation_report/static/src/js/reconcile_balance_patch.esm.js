/** Adds real-time Book Balance and Difference to the reconciliation screen
 *  header, next to the existing Global (statement) Balance.
 *  Also makes all three survive a page refresh by recovering the journal id
 *  from the view domain when props.context is empty (as happens on refresh).
 *  Patches the reconcile controller from tbip_account_reconcile. */
import {patch} from "@web/core/utils/patch";
import {formatMonetary} from "@web/views/fields/formatters";
import {ReconcileController} from "@tbip_account_reconcile/js/reconcile/reconcile_controller.esm";

patch(ReconcileController.prototype, {
    get journalId() {
        // Base behaviour: from the action context.
        const fromContext = super.journalId;
        if (fromContext) {
            return fromContext;
        }
        // Fallback for page refresh: recover from the view domain, which
        // typically contains ["journal_id", "=", <id>].
        const domain = this.props.domain || [];
        for (const leaf of domain) {
            if (
                Array.isArray(leaf) &&
                leaf[0] === "journal_id" &&
                (leaf[1] === "=" || leaf[1] === "in")
            ) {
                return Array.isArray(leaf[2]) ? leaf[2][0] : leaf[2];
            }
        }
        return false;
    },

    async updateJournalInfo() {
        await super.updateJournalInfo();
        const journalId = this.journalId;
        if (!journalId) {
            return;
        }
        try {
            const result = await this.orm.call("account.journal", "read", [
                [journalId],
                ["recon_book_balance", "recon_uncleared", "recon_difference"],
            ]);
            if (result && result.length) {
                this.state.reconBookBalance = result[0].recon_book_balance || 0;
                this.state.reconUncleared = result[0].recon_uncleared || 0;
                this.state.reconDifference = result[0].recon_difference || 0;
            }
        } catch (e) {
            // Never let this extra info break the reconcile screen.
        }
    },

    get reconBookBalanceStr() {
        const v = (this.state && this.state.reconBookBalance) || 0;
        return formatMonetary(v, {currencyId: this.state.currency});
    },

    get reconUnclearedStr() {
        const v = (this.state && this.state.reconUncleared) || 0;
        return formatMonetary(v, {currencyId: this.state.currency});
    },

    get reconDifferenceStr() {
        const v = (this.state && this.state.reconDifference) || 0;
        return formatMonetary(v, {currencyId: this.state.currency});
    },
});