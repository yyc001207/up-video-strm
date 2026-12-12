/// <reference types="vite/client" />

/**
 * 前端版本号，由 vite.config.ts 的 define 从 package.json 注入。
 * 唯一版本源仍是 packaging/bump_version.py 同步的 package.json。
 */
declare const __APP_VERSION__: string
