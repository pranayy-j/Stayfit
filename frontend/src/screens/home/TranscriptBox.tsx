import { StyleSheet, Text, TextInput, View } from 'react-native';

import { MAX_TRANSCRIPT_CHARS } from '../../api/client';
import { PencilIcon } from '../../components/icons';
import { Spinner } from '../../components/Spinner';
import { border, colors, em, fonts, radius } from '../../theme';

type Props = {
  value: string;
  editable: boolean;
  transcribing: boolean;
  onChangeText: (text: string) => void;
  onFocus: () => void;
};

/** "TRANSCRIPT" label and the text box; typeable except while recording or sending. */
export function TranscriptBox({ value, editable, transcribing, onChangeText, onFocus }: Props) {
  return (
    <View style={styles.wrap}>
      <View style={styles.labelRow}>
        <Text style={styles.label} nativeID="transcript-label">
          Transcript
        </Text>
        {editable && value.length > 0 && (
          <View style={styles.hint}>
            <PencilIcon />
            <Text style={styles.hintText}>Tap to edit</Text>
          </View>
        )}
      </View>
      <View>
        <TextInput
          value={value}
          onChangeText={onChangeText}
          onFocus={onFocus}
          editable={editable}
          multiline
          maxLength={MAX_TRANSCRIPT_CHARS}
          placeholder={transcribing ? undefined : 'Type here, or hold the mic and talk'}
          placeholderTextColor={colors.placeholder}
          accessibilityLabelledBy="transcript-label"
          textAlignVertical="top"
          style={styles.input}
        />
        {transcribing && (
          <View style={styles.overlay} pointerEvents="none">
            <Spinner size={18} />
            <Text style={styles.overlayText}>Turning your voice into text…</Text>
          </View>
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 8 },
  labelRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  label: {
    fontFamily: fonts.bodyBold,
    fontSize: 13,
    letterSpacing: em(0.08, 13),
    textTransform: 'uppercase',
    color: colors.ink,
  },
  hint: { flexDirection: 'row', alignItems: 'center', gap: 5 },
  hintText: { fontFamily: fonts.bodySemi, fontSize: 13, color: colors.inkSoft },
  input: {
    height: 116,
    backgroundColor: colors.white,
    borderWidth: border.base,
    borderColor: colors.ink,
    borderRadius: radius.input,
    paddingVertical: 12,
    paddingHorizontal: 14,
    fontFamily: fonts.body,
    fontSize: 16,
    lineHeight: 23,
    color: colors.ink,
  },
  overlay: {
    ...StyleSheet.absoluteFill,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 10,
  },
  overlayText: { fontFamily: fonts.bodySemi, fontSize: 15, color: colors.inkSoft },
});
