import { copyFileSync, renameSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { join } from 'node:path'

const web = fileURLToPath(new URL('../', import.meta.url))
const root = fileURLToPath(new URL('../../', import.meta.url))
const output = join(web, 'dist-moonlit')

renameSync(join(output, 'moonlit.html'), join(output, 'index.html'))
for (const name of ['LICENSE', 'NOTICE', 'LICENSE-SCOPE.md', 'TRADEMARKS.md']) {
  copyFileSync(join(root, name), join(output, name))
}
