import { mergeConfig } from 'vite'
import config from '../vite.config.js'

export default mergeConfig(config, {
  // Test stubs inject Maps explicitly. Never bundle a developer's browser key.
  define: {
    'import.meta.env.VITE_GOOGLE_MAPS_API_KEY': JSON.stringify(''),
    'import.meta.env.VITE_GOOGLE_MAPS_MAP_ID': JSON.stringify(''),
  },
  build: {
    rolldownOptions: { input: ['index.html', 'tests/warehouse.html'] },
  },
})
