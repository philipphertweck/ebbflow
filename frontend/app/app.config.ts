// Controls are 42px high on desktop and at least 44px below 1024px.
const HEIGHT = 'min-h-11 lg:min-h-[42px]'
const BUTTON = `${HEIGHT} text-[15px] px-3.5`
const PANEL = 'ring-0 bg-panel text-ink hover:bg-line active:bg-line disabled:bg-panel aria-disabled:bg-panel'
// 16px on phones: iOS zooms into smaller fields.
const field = () => ({
  variants: {
    size: { md: { base: `${HEIGHT} px-3 text-[16px]/5 lg:text-[15px]/5` } },
    variant: { outline: 'bg-panel text-ink ring-0' }
  }
})
const ITEM = 'text-[15px] items-center max-lg:min-h-11'
const list = () => {
  const { variants } = field()
  return { variants: { ...variants, size: { md: { ...variants.size.md, item: ITEM } } } }
}

export default defineAppConfig({
  ui: {
    colors: { primary: 'blue', neutral: 'slate' },
    button: {
      slots: { base: 'font-semibold justify-center' },
      variants: {
        size: { sm: { base: `${HEIGHT} px-3` }, md: { base: BUTTON }, lg: { base: BUTTON }, xl: { base: BUTTON } }
      },
      compoundVariants: [
        { square: true, class: 'min-w-11 lg:min-w-[42px] px-0' },
        // The button blue differs from the link blue (--ui-primary) in dark mode.
        { color: 'primary', variant: 'solid', class: 'bg-blue text-on-blue hover:bg-blue hover:brightness-90 active:bg-blue disabled:bg-blue disabled:hover:brightness-100 aria-disabled:bg-blue' },
        { color: 'primary', variant: 'outline', class: PANEL },
        { color: 'neutral', variant: 'outline', class: PANEL }
      ]
    },
    input: field(),
    // The chips look like the tag chips of the transaction list.
    inputTags: { ...field(), slots: { item: 'min-h-[26px] px-2 gap-1 rounded-md font-normal bg-page text-ink ring-line' } },
    textarea: field(),
    select: list(),
    selectMenu: list(),
    dropdownMenu: { slots: { content: 'min-w-48' }, variants: { size: { md: { item: ITEM, label: 'text-[15px]' } } } },
    modal: {
      slots: {
        content: 'divide-y-0 max-sm:inset-0 max-sm:top-0 max-sm:left-0 max-sm:translate-x-0 max-sm:translate-y-0 max-sm:w-full max-sm:max-w-none max-sm:h-dvh max-sm:max-h-none max-sm:rounded-none max-sm:ring-0',
        title: 'text-base',
        close: 'top-2.5 end-3'
      },
      variants: { overlay: { true: { overlay: 'bg-scrim' } }, fullscreen: { false: { content: 'shadow-none' } } }
    },
    slideover: { slots: { overlay: 'bg-scrim', content: 'divide-y-0 sm:shadow-none', title: 'text-base', close: 'top-2.5 end-3' } },
    alert: {
      slots: { title: 'text-[15px]' },
      compoundVariants: [
        { variant: 'subtle', class: { root: 'ring-0' } },
        { color: 'neutral', variant: 'subtle', class: { root: 'bg-panel' } }
      ],
      defaultVariants: { variant: 'subtle' }
    },
    toaster: { slots: { viewport: 'max-lg:bottom-24' } }
  }
})
