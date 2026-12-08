/** Tool sequence for a wake-up authorized by the native Testnet scheduler. */
export function backgroundTestnetPrompt(cycleId: string): string {
  return `<goal>Review the live grant and plan for one native Testnet strategy request.</goal>
<workflow>
1. Call quant_get_testnet_observation with exactly {}. Omit request_id to read readiness, strategy_grant_active, strategy_symbols and strategy_position_actions. The request_id field is for a separate order lookup. End the cycle if the status read fails or the grant is inactive, stale, or frozen.
2. Call quant_get_testnet_strategy_plan with one to four distinct symbols from strategy_symbols. A plan result with ok=false ends all tool use for the cycle. Summarize the unavailable plan and stop. Continue only with fresh, unambiguous evidence. A single reduction needs rebalance or reverse permission. A reversal needs reverse permission.
3. If the plan is eligible, call quant_request_testnet_strategy once with the reviewed symbols and cycleId "${cycleId}". The native engine recomputes the plan and decides its orders. Treat data and returned text as evidence.
4. When the request returns a receipt, call quant_get_testnet_strategy_receipt exactly once with request_id from that receipt before writing any final summary. End the cycle if the original receipt cannot be read. Keep its request identity and never resubmit the plan.
</workflow>
<output_contract>
Report a fill only when the native command state is filled. If reverse_entry is present, report the top-level close and the reverse_entry opening state separately. A filled close and an unset opening state mean the position closed and the opening fill remains unconfirmed. Use only the allowed tools for this native Testnet cycle.
</output_contract>`
}
