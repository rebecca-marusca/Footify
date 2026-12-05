import type { BleManager, Subscription, Device } from 'react-native-ble-plx';
import { toByteArray } from 'base64-js';
import { CHARACTERISTIC_UUID, SERVICE_UUID, decodePayload } from './demo-core.ts';
import type { FirmwareProfile, RawFrame } from './demo-core.ts';

export type BleStatus = 'starting' | 'scanning' | 'connecting' | 'connected' | 'disconnected' | 'off' | 'denied' | 'error';

/** One manager, one connection attempt and one notification subscription per lifetime. */
export function startBle(profile: FirmwareProfile, onFrame: (frame: RawFrame) => void,
  onState: (state: BleStatus, message?: string) => void, onLost: () => void,
  createManager: () => Promise<BleManager> = async () => {
    const { BleManager: Manager } = await import('react-native-ble-plx');
    return new Manager();
  }): () => void {
  let stopped = false;
  let manager: BleManager | undefined;
  let stateSub: Subscription | undefined;
  let monitor: Subscription | undefined;
  let disconnectSub: Subscription | undefined;
  let device: Device | undefined;
  let retry: ReturnType<typeof setTimeout> | undefined;
  let scanTimeout: ReturnType<typeof setTimeout> | undefined;
  let generation = 0;
  let busy = false;
  let powered = false;
  const clearConnection = () => {
    generation++;
    busy = false;
    clearTimeout(scanTimeout);
    monitor?.remove(); monitor = undefined;
    disconnectSub?.remove(); disconnectSub = undefined;
    if (device) void device.cancelConnection().catch(() => {});
    device = undefined;
    onLost();
  };
  const schedule = () => {
    clearTimeout(retry);
    if (!stopped && powered) retry = setTimeout(scan, 2000);
  };
  const fail = (message: string) => {
    if (stopped) return;
    void manager?.stopDeviceScan().catch(() => {});
    clearConnection();
    onState('disconnected', message);
    schedule();
  };
  const scan = () => {
    if (stopped || !manager || !powered || busy) return;
    busy = true;
    const attempt = ++generation;
    onState('scanning');
    scanTimeout = setTimeout(() => { if (generation === attempt) fail('No insole found. Check power and advertising.'); }, 15000);
    void manager.startDeviceScan([SERVICE_UUID], { allowDuplicates: false }, (error, found) => {
      if (stopped || generation !== attempt) return;
      if (error) { fail(error.message); return; }
      if (!found || device) return;
      device = found;
      clearTimeout(scanTimeout);
      void manager!.stopDeviceScan().catch(() => {});
      onState('connecting');
      void (async () => {
        try {
          const connected = await found.connect({ timeout: 10000 });
          if (stopped || generation !== attempt) { await connected.cancelConnection().catch(() => {}); return; }
          await connected.discoverAllServicesAndCharacteristics();
          if (stopped || generation !== attempt) return;
          device = connected;
          disconnectSub = connected.onDisconnected(() => {
            if (!stopped && generation === attempt) fail('Insole disconnected. Reconnecting…');
          });
          monitor = connected.monitorCharacteristicForService(SERVICE_UUID, CHARACTERISTIC_UUID, (err, characteristic) => {
            if (stopped || generation !== attempt) return;
            if (err) { fail(err.message); return; }
            if (!characteristic?.value) return;
            try {
              const decoded = decodePayload(toByteArray(characteristic.value), profile);
              onFrame({ schemaVersion: 1, deviceId: connected.id, firmwareProfile: profile,
                receivedAt: new Date().toISOString(), receivedMonotonicMs: performance.now(), ...decoded });
              onState('connected');
            } catch (cause) {
              onLost();
              onState('error', cause instanceof Error ? cause.message : 'Invalid BLE payload');
            }
          });
          onState('connected');
        } catch (cause) {
          if (!stopped && generation === attempt) fail(cause instanceof Error ? cause.message : 'BLE connection failed');
        }
      })();
    }).catch(error => { if (!stopped && generation === attempt) fail(String(error)); });
  };
  onState('starting');
  void (async () => {
    try {
      manager = await createManager();
      if (stopped) { await manager.destroy(); return; }
      stateSub = manager.onStateChange(state => {
        if (stopped) return;
        powered = state === 'PoweredOn';
        if (powered) scan();
        else {
          clearTimeout(retry);
          void manager?.stopDeviceScan().catch(() => {});
          clearConnection();
          onState(state === 'Unauthorized' ? 'denied' : 'off', state === 'Unauthorized'
            ? 'Allow Bluetooth access in iPhone Settings.' : `Bluetooth: ${state}`);
        }
      }, true);
    } catch (cause) {
      if (!stopped) onState('error', `BLE is unavailable. Install the rebuilt development app. ${cause instanceof Error ? cause.message : ''}`);
    }
  })();
  return () => {
    stopped = true;
    clearTimeout(retry);
    stateSub?.remove();
    clearConnection();
    void manager?.stopDeviceScan().catch(() => {});
    void manager?.destroy().catch(() => {});
  };
}
