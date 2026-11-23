// node --import ./register.mjs で vue_loader.mjs を効かせる。
import { register } from 'node:module'
register('./vue_loader.mjs', import.meta.url)
