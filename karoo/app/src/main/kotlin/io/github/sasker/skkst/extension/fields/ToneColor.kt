package io.github.sasker.skkst.extension.fields

import androidx.annotation.ColorRes
import io.github.sasker.skkst.R
import io.github.sasker.skkst.core.display.Tone

/** Color de fondo de cada tono, el mismo en campos y avisos. null: sin color. */
@ColorRes
fun Tone.colorRes(): Int? = when (this) {
    Tone.NONE -> null
    Tone.BETTER -> R.color.kst_better
    Tone.NEUTRAL -> R.color.kst_neutral
    Tone.WORSE -> R.color.kst_worse
    Tone.HIGHLIGHT -> R.color.kst_highlight
    Tone.INFO -> R.color.kst_info
    Tone.VOID -> R.color.kst_void
}
