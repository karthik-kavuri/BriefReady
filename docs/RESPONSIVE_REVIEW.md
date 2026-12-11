# Phone and tablet layout review

The dashboard, project list and all six project sections were checked at browser widths of 320, 390, 820, 1024 and 1440 pixels. Final checks showed document width matching viewport width across all 40 combinations.

## Changes

- Navigation becomes a drawer below 1024px. A saved collapsed-desktop preference no longer collapses phone navigation. Opening the drawer locks background scrolling and focus, Escape closes it, and following a link closes it.
- Phones use a labelled project-section selector. Tablets show all six sections in a three-column grid. Wide screens retain the single-row section bar.
- Request and brief workspaces stack when their available content width is below 850px, including when a desktop sidebar reduces that width.
- Project names wrap, and the project-list search and creation controls stack on narrow phones.
- Budget summary cards use two columns on phones. Chart legends wrap to the available width.
- Buttons and editor tools have larger touch targets. Small-screen and coarse-pointer form text uses 16px to avoid iOS focus zoom. The editor toolbar follows the mobile header height.
- Dialogs use opacity animation so their centering transform remains intact. Phone document previews and creation dialogs stay within 16px side margins and scroll vertically.

## Browser verification

The editor, formatting toolbar, document preview, project-creation dialog, drawer scroll lock, Escape behavior and restored desktop-collapse state were tested at phone sizes. Desktop and tablet sections were checked after their content had rendered. The existing verification project's response history is empty, so that page was checked in its empty state. Tests used browser viewport overrides, not physical devices.

Width measurements are saved in [workspace checks](screenshots/responsive-workspace-checks.json) and [project-list checks](screenshots/responsive-project-list-checks.json). The production build includes TypeScript and lint checks.
