import { QuartzTransformerPlugin } from "../types"

// A note with `unlisted: true` is a page like any other and in none of the
// site's lists: not in search, the menu, the backlinks, the graph or the
// sitemap. The plugins that make those look for `unlisted` on the file, and
// nothing in Quartz sets it from the note.
//
// The word pages use it (the generator's word_pages.py): about 2,700 pages of
// ayaat that are all elsewhere on the site. Listed, every ayah's backlinks would
// name each of its words, and every reader would download their text to search.
export const Unlisted: QuartzTransformerPlugin = () => ({
  name: "Unlisted",
  htmlPlugins() {
    return [
      () => (_tree, file) => {
        const data = file.data as { unlisted?: boolean; frontmatter?: { unlisted?: unknown } }
        if (data.frontmatter?.unlisted === true) data.unlisted = true
      },
    ]
  },
})
