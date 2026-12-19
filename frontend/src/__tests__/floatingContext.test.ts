import { describe, expect, it } from 'vitest'
import type { AppContext } from 'vue'

import { getFloatingAppContext, setFloatingAppContext } from '@/components/appContext'

describe('appContext', () => {
  it('未初始化时返回 null', () => {
    expect(getFloatingAppContext()).toBeNull()
  })

  it('记录并返回应用上下文', () => {
    const context = { components: {}, directives: {}, provides: {} } as unknown as AppContext

    setFloatingAppContext(context)

    expect(getFloatingAppContext()).toBe(context)
  })
})
