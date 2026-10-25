import { QuartzComponent, QuartzComponentConstructor } from "./types"
// @ts-ignore
import earlyScript from "./scripts/settings.inline"
// @ts-ignore
import panelScript from "./scripts/settingsPanel.inline"

/**
 * The Settings button and panel: every option a reader can choose (the theme,
 * what a surah's page shows, …), from the one table in scripts/settings.ts.
 * It took the darkmode plugin's place in the left sidebar's toolbar, beside
 * Search, and on a phone the theme's place in the thumb bar. Placed by
 * loadQuartzLayout in quartz/plugins/loader/config-loader.ts.
 *
 * The panel's contents are drawn by its script; the button starts hidden and
 * the script shows it, so with scripts off there is no button that does
 * nothing.
 */
export default (() => {
  const Settings: QuartzComponent = () => (
    <>
      <button
        type="button"
        class="settings-btn"
        aria-label="Settings"
        aria-haspopup="dialog"
        aria-expanded="false"
        aria-controls="settings"
        hidden
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
        >
          <path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z" />
          <circle cx="12" cy="12" r="3" />
        </svg>
        <span class="settings-word">Settings</span>
      </button>
      <dialog id="settings" class="settings" aria-labelledby="settings-title">
        <div class="settings-head">
          <h2 id="settings-title">Settings</h2>
          <button type="button" class="settings-close" aria-label="Close">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M6 6l12 12M18 6 6 18" />
            </svg>
          </button>
        </div>
        <form class="settings-form" method="dialog"></form>
      </dialog>
    </>
  )

  Settings.beforeDOMLoaded = earlyScript
  Settings.afterDOMLoaded = panelScript

  return Settings
}) satisfies QuartzComponentConstructor
