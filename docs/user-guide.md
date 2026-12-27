# Operator and terminal user guide

This guide is for day-to-day users. It does not require access to application settings or the Snipe-IT API token.

## Before you start

- Make sure the terminal is connected to the same reachable network as Snipe Bridge.
- Open the operator panel in a current browser.
- Open `/terminal` on the handheld scanner.
- Make sure barcode scanning is configured to append Enter.

## 1. Sign in

Open the operator URL and sign in with the configured identity provider. Use the local administrator form only if you are the administrator responsible for the installation.

![Snipe Bridge sign-in](images/login.png)

The interface language follows your user session and can be changed with **PL** and **EN** at the bottom of the menu. A paired terminal changes its language together with the panel. Before pairing, the terminal language can be changed from its header.

## 2. Pair the terminal

The operator panel shows a single-use QR code.

![Operator panel with pairing QR](images/operator.png)

On the terminal:

1. Keep the cursor in the pairing scan field.
2. Scan the QR shown on the operator computer.
3. If QR scanning is unavailable, choose **Enter code manually** on the operator panel and type the six-digit code displayed by the terminal.

![Terminal pairing screen](images/terminal-pairing.png)

The QR expires after a short time and can only be used once. Generate a new QR if it has expired. Pairing does not expose the Snipe-IT API token.

## 3. Choose an operation

After pairing, choose one of four workflows. They are always in the menu on the left:

- **Single checkout** — one asset at a time;
- **Batch checkout** — multiple assets, one final confirmation;
- **Single return** — one asset at a time;
- **Batch return** — multiple assets, one final confirmation.

On a phone, open the menu with the button at the top. The terminal changes only after you start the operation with the yellow button, as described below.

## 4. Checkout

Search for the recipient by name or e-mail and select the correct Snipe-IT user. The button then repeats the name, for example **Check out to: Alex Morgan**. Check it and press it.

![Recipient selected in the operator panel](images/operator-checkout.png)

Continue on the terminal:

1. Scan an Asset Tag, serial number, configured additional tag, or Snipe-IT asset QR.
2. Verify the recipient, manufacturer/model, Asset Tag, serial number, and optional asset name.
3. Press the green key or the green confirmation button.
4. Press the red key or cancel button if the item is wrong.

![Asset confirmation on the terminal](images/terminal-confirmation.png)

The configured checkout status is applied after a successful Snipe-IT checkout.

## 5. Return

Return does not require choosing a person. The current assignee is read from the scanned asset.

1. Select single or batch return in the operator panel.
2. Select the status after the return: **Ready to deploy** or **Pending · Needs service**. Press **Start return**.
3. Scan the asset.
4. Verify the asset and current assignee.
5. Confirm with the green key/button.

The bridge refuses an invalid return when the asset is not assigned or does not meet the configured status/meta-status rules. If service is required, the selected service status is applied and the action note records that choice.

## 6. Batch operations

Scan each item once. The newest item is at the top of the list. A duplicate scan displays a message and does not create a second list entry.

Before final confirmation:

- review the item count and every asset;
- use **Remove** on the relevant list entry when an item was added by mistake;
- verify the removal screen, then confirm with green or cancel with red;
- choose **Confirm list** or press the green key only when the batch is complete.

**Clear list** or the red key removes every item from the list.

A completed batch clears the terminal list. When some items fail, they stay on the list with the reason. Solve the problem and confirm the list again, or remove the item. There is no need to scan it again.

![Batch list with an item that failed](images/terminal-batch.png)

The terminal shows a green band after a success and a red band after an error or a duplicate. In the operation history, duplicates are yellow.

## 7. Change mode without pairing again

Use the operator panel to select and start another workflow. The terminal loads the new screen automatically within a few seconds. Do not scan while it shows **Loading**. In safe mode, press **Refresh mode** on the terminal. If the terminal remains on the previous workflow, wait for its refresh interval; only then use a manual refresh.

After an operation starts, the panel shows what the terminal is set to do. **Undo** is available there for 30 seconds, until the terminal is used. It restores the previous operation, recipient, and scanned list.

On a computer, **Alt+1** to **Alt+4** select the four operations. The key is shown next to each operation. The switch at the bottom of the menu selects the light theme, the dark theme, or the same theme as the system.

## 8. End the session

Use **End session** on the terminal or sign out of the operator panel. The pairing is removed and the operator panel shows a new QR code. Do not simply close the terminal browser if the device will be handed to another operator.

Inactive terminal sessions expire according to the administrator's configured idle timeout.

## Supported scan values

| Code content | Example |
|---|---|
| Asset Tag | `ASSET-00064` |
| Serial number | `SN-2026-0064` |
| Additional asset field | Organization-specific value |
| Snipe-IT asset URL | `https://snipe.example.org/hardware/64` |

For asset URLs, Snipe Bridge recognizes the `/hardware/<numeric ID>` path independently of the Snipe-IT hostname.

## When something goes wrong

- **No asset found:** check that the complete barcode was scanned and that the asset exists in Snipe-IT.
- **QR expired or already used:** generate and scan a new pairing QR.
- **Asset cannot be returned:** verify its assignment and status in Snipe-IT.
- **Wrong recipient:** cancel before confirming and choose the correct person in the operator panel.
- **Terminal does not change mode:** wait briefly, then refresh once. Report repeated failures to the administrator.
- **The terminal shows "The server did not answer":** check the list or the operation history first, because the operation may already be done. Then try again.
- **The terminal browser becomes unstable:** ask the administrator to enable terminal safe mode or disable asset images.

Every completed or rejected operation appears in your **Operation history**. Contact an administrator with the timestamp, Asset Tag, and displayed message when support is required.
