import { defineStore } from 'pinia'
import { api } from '../api'
import { mixColor } from '../constants'

export const useSettingsStore = defineStore('settings', {
  state: () => ({
    themeColor: localStorage.getItem('mitem_color') || '#4F6EF2',
    dark: localStorage.getItem('mitem_dark') === '1',
    authEnabled: false,
    loaded: false,
  }),
  actions: {
    apply() {
      const el = document.documentElement
      el.classList.toggle('dark', this.dark)
      el.style.setProperty('--el-color-primary', this.themeColor)
      const white = this.dark ? '#14171c' : '#ffffff'
      const black = this.dark ? '#0b0d10' : '#000000'
      for (const r of [3, 5, 7, 8, 9]) {
        el.style.setProperty(`--el-color-primary-light-${r}`, mixColor(this.themeColor, white, r / 10))
      }
      el.style.setProperty('--el-color-primary-dark-2', mixColor(this.themeColor, black, 0.2))
      const meta = document.querySelector('meta[name="theme-color"]')
      if (meta) meta.setAttribute('content', this.themeColor)
    },
    setColor(hex) {
      this.themeColor = hex
      localStorage.setItem('mitem_color', hex)
      this.apply()
    },
    setDark(v) {
      this.dark = v
      localStorage.setItem('mitem_dark', v ? '1' : '0')
      this.apply()
    },
    async load() {
      try {
        const s = await api.getSettings()
        if (s.appearance?.theme_color) {
          this.themeColor = s.appearance.theme_color
          localStorage.setItem('mitem_color', this.themeColor)
        }
        if (typeof s.appearance?.dark === 'boolean') {
          this.dark = s.appearance.dark
          localStorage.setItem('mitem_dark', this.dark ? '1' : '0')
        }
        this.authEnabled = !!s.auth?.enabled
        this.apply()
        this.loaded = true
      } catch { /* 未登录等场景忽略，本地偏好仍然生效 */ }
    },
    async saveAppearance() {
      await api.putSettings({ appearance: { theme_color: this.themeColor, dark: this.dark } })
    },
  },
})
