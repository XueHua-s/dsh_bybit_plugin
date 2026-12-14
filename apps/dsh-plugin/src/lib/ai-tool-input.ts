/** Input declarations shared by preflight and official tool registration. */
export const briefParameters = {
  type: 'object',
  additionalProperties: false,
  properties: {
    symbols: {
      type: 'array',
      maxItems: 4,
      items: { type: 'string' },
      description:
        'AI-selected candidate subset to analyze, up to 4. Omit this on the first call to get the candidate snapshot.',
    },
    category: { type: 'string', enum: ['linear', 'spot'], description: 'Defaults to linear.' },
  },
}
export const reviewParameters = {
  type: 'object',
  additionalProperties: false,
  properties: {
    category: { type: 'string', enum: ['linear', 'spot'], description: 'Defaults to linear.' },
    decisions: { type: 'integer', description: 'How many recent decisions to include, 1-15; defaults to 6.' },
  },
}

export function decisionParameters(internalPaper: boolean) {
  const decisionRequired = ['symbol', 'action', 'confidence', 'thesis', 'invalidation', 'horizonHours']
  const decisionProperties: Record<string, unknown> = {
    symbol: { type: 'string', description: 'One of the brief symbols.' },
    action: { type: 'string', enum: ['long', 'short', 'flat'], description: 'Open long or short, or close with flat.' },
    sizePct: { type: 'number', description: 'Required for a simulated long or short. Use 1-100 percent of AI equity.' },
    stopPct: { type: 'number', description: 'Required for a simulated long or short. Use 0.2-20 percent from entry.' },
    takePct: { type: 'number', description: 'Take-profit distance in percent, 0-50; 0 means no take-profit.' },
    confidence: {
      type: 'number',
      description: 'Probability this decision makes money, 0-1. Used for calibration scoring.',
    },
    horizonHours: {
      type: 'integer',
      description: 'Hours the thesis stays valid, 1-240; the position closes at market when it expires.',
    },
    thesis: { type: 'string', description: 'One or two sentences a reviewer could falsify.' },
    invalidation: { type: 'string', description: 'The observable event that proves the thesis wrong.' },
    category: { type: 'string', enum: ['linear', 'spot'], description: 'Defaults to linear.' },
  }

  return (backgroundCycleRequired: boolean): Record<string, unknown> => {
    const cycleId = { type: 'string', description: 'Exact current background-cycle receipt correlation id.' }
    if (backgroundCycleRequired && internalPaper) {
      const properties = {
        symbol: decisionProperties.symbol,
        action: decisionProperties.action,
        strategyId: { type: 'string', description: 'Copy strategy_id from the selected evidence.' },
        strategyVersion: { type: 'string', description: 'Copy version from the selected evidence.' },
        evidenceDigest: { type: 'string', description: 'Copy evidence_digest from the selected evidence.' },
        targetExposure: { type: 'number', description: 'Signed fraction of equity in [-1, 1].' },
        cycleId,
      }
      return { type: 'object', additionalProperties: false, required: Object.keys(properties), properties }
    }
    return {
      type: 'object',
      additionalProperties: false,
      required: backgroundCycleRequired ? [...decisionRequired, 'cycleId'] : decisionRequired,
      properties: backgroundCycleRequired ? { ...decisionProperties, cycleId } : decisionProperties,
    }
  }
}
