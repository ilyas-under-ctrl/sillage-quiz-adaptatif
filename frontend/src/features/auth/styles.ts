/** Auth inputs: a touch taller than the app default, for thumbs. */
export const CLASSE_CHAMP = 'h-11'

/**
 * <PasswordInput> keeps its own thin focus ring; these wrapper rules give it the
 * same 3 px ring, height and error border as <Input>.
 */
export const CLASSE_MOT_DE_PASSE =
  '[&_input]:h-11 [&_input]:text-base md:[&_input]:text-sm [&_input:focus-visible]:border-ring [&_input:focus-visible]:ring-[3px] [&_input:focus-visible]:ring-ring [&_input[aria-invalid=true]]:border-destructive'

/** Link to the other auth page: accent ink, ~40 px hit area without changing the line height. */
export const CLASSE_LIEN_AUTH =
  '-my-2.5 rounded-sm py-2.5 font-medium text-nowrap text-primary underline-offset-4 hover:underline focus-visible:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring'
