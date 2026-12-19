## `styling.css`

This file is a list of VCSS paths and styling that will be appended to them.  
By the nature of this method modifications done here may break the original XML or CSS that gets updated resulting in a bad layout.  
In such cases, a repatch or a slight modification is required.

If you encounter errors while patching, it's most likely that your CSS is invalid or the path is wrong. Check `logs/resourcecompiler.txt` in the Minify folder for more information.

For Source 2 flavored CSS properties, refer to: [Valve Developer Community Wiki](https://developer.valvesoftware.com/wiki/Dota_2_Workshop_Tools/Panorama/CSS_Properties).  
To live inspect the layout, open the workshop tools and press <kbd>F6</kbd> and select the element you'd like to select from the XML.

Syntax:

```css
/* g|c:path/to/vcss_file_without_extension */
example_selector {
  property: value;
}
/* it can also override definitions */
@define foo: bar;
@keyframes 'anim-name' {
  progress {
    property: value;
  }
}
```

### Dynamic Styling (Placeholders)

You can use settings defined in your `manifest.json` directly within your `styling.css` using the `<&key>` syntax. These placeholders are replaced with the user-configured values during the patching process.

**Example**:
If you have a color picker in `manifest.json`:

```json
{
  "key": "my_custom_color",
  "text": "Header Color",
  "default": "#00FF00FF",
  "type": "color"
}
```

You can use it in your `styling.css`:

```css
/* g:panorama/styles/main_styles */
.HeaderLabel {
  color: <&my_custom_color>;
}
```

### Conditional Styling

Rules can be wrapped in `/* if:<setting> */` / `/* endif */` comments to apply
them only when a setting from `manifest.json` is truthy. The blocks can be nested
and are evaluated before the `/* g: */` / `/* c: */` path markers. A `checkbox`
is the usual control for this:

```css
/* g:panorama/styles/main_styles */
/* if:example_checkbox */
.HeaderLabel {
  color: red;
}
/* endif */
```

## `xml.json`

This file allows you to modify Valve's XML (Panorama) files dynamically. It uses a key-value structure where the key is the path to the XML file in the VPK (e.g., `panorama/layout/popups/popup_accept_match.xml`) and the value is a list of modification actions.

Example:

```json
{
  "panorama/layout/popups/popup_accept_match.xml": [
    {
      "action": "add_script",
      "src": "s2r://panorama/scripts/popups/popup_auto_accept_match.vjs"
    },
    {
      "action": "set_attribute",
      "selector": "PopupAcceptMatch",
      "attribute": "onload",
      "value": "AcceptMatchPopup()"
    }
  ]
}
```

Supported actions:

| Action              | Fields                            | Description                                       |
| ------------------- | --------------------------------- | ------------------------------------------------- |
| `add_script`        | `src`                             | Adds a script include to the `<scripts>` section. |
| `add_style_include` | `src`                             | Adds a style include to the `<styles>` section.   |
| `set_attribute`     | `selector`, `attribute`, `value`  | Sets an attribute on an element.                  |
| `add_child`         | `selector`, `xml`                 | Appends an XML element to a parent.               |
| `move_into`         | `selector`, `new_parent_selector` | Moves an element into a new parent.               |
| `insert_after`      | `selector`, `xml`                 | Inserts an XML element after a target.            |
| `insert_before`     | `selector`, `xml`                 | Inserts an XML element before a target.           |

Selectors support a tag name, `#id`, `.class`, and `[attribute=value]` parts.

Every action can include `"if"` (alias `"condition"`) naming a setting from
`manifest.json`; the action is skipped when that setting is falsy. All string
values, including the file paths used as keys, support `<&setting_key>`
interpolation:

```json
{
  "panorama/layout/popups/popup_accept_match.xml": [
    {
      "action": "set_attribute",
      "selector": "PopupAcceptMatch",
      "attribute": "onload",
      "value": "AcceptMatchPopup()",
      "if": "example_checkbox"
    }
  ]
}
```

## Mod Settings & Custom Buttons

Mods can expose configurable settings to the user's **Settings Menu** via the `settings` array in `manifest.json`. Supported types are `inputbox`, `checkbox`, `combo`, `number`, `slider`, `color`, `list`, and `button`.

These settings can also drive conditional content in `blacklist.txt`, `styling.css`, `xml.json`, `replacer.json`, and `remap.json`, or be inserted with `<&key>`. See [Mod Structure](mod-structure.md) for the condition syntax.

### Custom Function Buttons

Besides standard inputs like checkboxes or color pickers, you can create a button that invokes a Python function from your mod's `script_utility.py`.

1. **Define the button in `manifest.json`**:
   The `key` should match the name of the function you want to call.

   ```json
   {
     "key": "fetch_latest_data",
     "text": "Sync Hero Grids",
     "force": true,
     "type": "button"
   }
   ```

2. **Implement the function in `script_utility.py`**:

   ```python
   def fetch_latest_data():
       # Your custom logic here
       print("Fetching latest grids...")
   ```

When the user clicks the button in the Minify settings, `fetch_latest_data()` will be executed.
