import '@testing-library/jest-dom/vitest'
import { afterEach } from 'vitest'
import { cleanup } from '@testing-library/react'

afterEach(() => cleanup())

// jsdom has no layout, so scrolling is a no-op in tests.
Element.prototype.scrollIntoView = function scrollIntoView() {}
