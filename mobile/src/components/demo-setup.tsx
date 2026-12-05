import { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { SENSOR_IDS } from '@/telemetry/types';
import { AppColors } from '@/constants/app-colors';
import type { DemoSettings, RawFrame } from '@/telemetry/demo-core';

export function DemoSetup({ settings, apply, raw, fresh }: {
  settings: DemoSettings; apply: (settings: DemoSettings) => void; raw: RawFrame | null; fresh: boolean;
}) {
  const [draft, setDraft] = useState(settings);
  const [references, setReferences] = useState(settings.assignments.map(a => ({ released: String(a.released), pressed: String(a.pressed) })));
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const edit = (index: number, patch: Partial<DemoSettings['assignments'][number]>) => {
    setSaved(false);
    setDraft(current => ({ ...current, assignments: current.assignments.map((a, i) => i === index ? { ...a, ...patch } : a) as DemoSettings['assignments'] }));
  };
  return <View style={styles.card}>
    <Text style={styles.title}>Device setup</Text>
    <Text style={styles.note}>One ESP32 · two live sensors. Positions are demo assignments. Defaults scale ADC 0–4095 into demo values, not grams.</Text>
    <View style={styles.row}>{(['hw', 'main'] as const).map(profile =>
      <Pressable key={profile} accessibilityRole="button" onPress={() => { setSaved(false); setDraft({ ...draft, profile }); }} style={[styles.button, draft.profile === profile && styles.selected]}>
        <Text style={[styles.buttonText, draft.profile === profile && styles.selectedButtonText]}>{profile === 'hw' ? 'HW: timestamp + values' : 'Main: values only'}</Text>
      </Pressable>)}</View>
    <Text style={styles.note}>Main firmware skips unchanged readings. The demo pauses after 3 seconds without an update.</Text>
    {draft.assignments.map((a, index) => <View key={index} style={styles.sensor}>
      <Text style={styles.title}>Sensor {index + 1} · ADC {fresh ? raw?.rawAdc[index] ?? '—' : '—'}</Text>
      <View style={styles.row}>{(['left', 'right'] as const).map(side => <Pressable key={side} accessibilityRole="button" style={[styles.button, a.side === side && styles.selected]} onPress={() => edit(index, { side })}><Text style={[styles.buttonText, a.side === side && styles.selectedButtonText]}>{side}</Text></Pressable>)}</View>
      <View style={styles.row}>{SENSOR_IDS.map(sensorId => <Pressable key={sensorId} accessibilityRole="button" style={[styles.button, a.sensorId === sensorId && styles.selected]} onPress={() => edit(index, { sensorId })}><Text style={[styles.buttonText, styles.small, a.sensorId === sensorId && styles.selectedButtonText]}>{sensorId.replaceAll('_', ' ')}</Text></Pressable>)}</View>
      {(['released', 'pressed'] as const).map(kind => <View key={kind} style={styles.row}>
        <Text style={styles.reference}>{kind}</Text>
        <TextInput accessibilityLabel={`Sensor ${index + 1} ${kind} reference`} keyboardType="number-pad" value={references[index][kind]} style={styles.input}
          onChangeText={value => { setSaved(false); setReferences(current => current.map((r, i) => i === index ? { ...r, [kind]: value } : r)); }} />
        <Pressable disabled={!fresh || !raw} accessibilityRole="button" style={[styles.button, !fresh && styles.disabled]} onPress={() => {
          if (raw && fresh) { setSaved(false); setReferences(current => current.map((r, i) => i === index ? { ...r, [kind]: String(raw.rawAdc[index]) } : r)); }
        }}><Text style={styles.buttonText}>Use current ADC</Text></Pressable>
      </View>)}
    </View>)}
    <Pressable accessibilityRole="button" style={[styles.button, styles.selected]} onPress={() => {
      try {
        if (references.some(r => !/^\d+$/.test(r.released) || !/^\d+$/.test(r.pressed))) throw new Error('Enter whole-number reference values');
        apply({ ...draft, assignments: draft.assignments.map((a, i) => ({ ...a, released: Number(references[i].released), pressed: Number(references[i].pressed) })) as DemoSettings['assignments'] });
        setError(null); setSaved(true);
      } catch (cause) { setError(cause instanceof Error ? cause.message : 'Invalid settings'); }
    }}><Text style={styles.selectedButtonText}>Apply setup</Text></Pressable>
    {saved && <Text style={styles.note}>Applied. Balance starts a new demo connection.</Text>}
    {error && <Text style={styles.error}>{error}</Text>}
  </View>;
}

const styles = StyleSheet.create({
  card: { backgroundColor: AppColors.surface, padding: 16, borderRadius: 20, gap: 12 },
  title: { color: AppColors.text, fontSize: 15, fontWeight: '700' },
  note: { color: AppColors.muted, fontSize: 12, lineHeight: 18 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center' },
  button: { backgroundColor: AppColors.surfaceRaised, padding: 10, borderRadius: 10 },
  selected: { backgroundColor: AppColors.accentStrong, borderWidth: 1, borderColor: AppColors.accent },
  buttonText: { color: AppColors.text, fontSize: 14 },
  selectedButtonText: { color: AppColors.background, fontWeight: '700' },
  disabled: { opacity: 0.4 }, sensor: { gap: 8, paddingVertical: 8 },
  small: { fontSize: 11 }, reference: { width: 60, fontSize: 12, color: AppColors.muted },
  input: { borderWidth: 1, borderColor: AppColors.border, borderRadius: 8, padding: 8, width: 80, color: AppColors.text, backgroundColor: AppColors.surfaceRaised },
  error: { color: AppColors.error, fontSize: 12 },
});
