import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach } from 'vitest';

// Vitest runs without globals, so Testing Library cannot register its own
// automatic cleanup. Unmounting between tests keeps queries unambiguous.
afterEach(() => {
  cleanup();
});
