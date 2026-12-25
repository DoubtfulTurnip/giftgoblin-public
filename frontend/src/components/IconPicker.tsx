import React, { useState } from 'react';
import { clsx } from 'clsx';

const WISHLIST_ICON_GROUPS = [
  { group: 'General',           icons: ['📋','🎁','🛒','🎯','⭐','📝','🗂️','🎀','🎊','🥳'] },
  { group: 'Occasions',         icons: ['🎂','🎄','🎃','🎆','💝','🪅','🎑','🎋','🎍','🎎'] },
  { group: 'Tech & Gaming',     icons: ['💻','📱','🎮','📷','🎧','🖥️','⌚','🎲','🕹️','🖨️'] },
  { group: 'Fashion',           icons: ['👗','👠','💄','👜','💍','🕶️','👟','🧣','🧤','👒'] },
  { group: 'Food & Drink',      icons: ['🍕','🍫','🍰','☕','🍷','🍣','🧁','🍔','🍜','🫖'] },
  { group: 'Sports & Health',   icons: ['⚽','🏋️','🎾','🏊','🚴','🧘','🏆','⛷️','🏄','🎽'] },
  { group: 'Home & Garden',     icons: ['🏠','🛋️','🌿','🕯️','🪴','🍳','🛁','🪞','🧹','🌻'] },
  { group: 'Hobbies & Arts',    icons: ['📚','🎵','🎨','🧩','✈️','🎭','🎬','📸','🧶','🎸'] },
  { group: 'Kids & Toys',       icons: ['🧸','🎪','🪆','🎠','🚂','🎡','🪀','🎈','🤖','🦄'] },
  { group: 'Beauty & Wellness', icons: ['💆','🧴','💅','🌸','🧖','🪷','🫧','🧼','💊','🏥'] },
  { group: 'Travel',            icons: ['✈️','🗺️','🏖️','⛺','🚢','🏔️','🗼','🎑','🌍','🧳'] },
  { group: 'Pets',              icons: ['🐶','🐱','🐰','🐟','🐦','🦜','🐢','🐾','🦮','🐈'] },
  { group: 'Family & Love',     icons: ['👨‍👩‍👧','👶','👵','👴','👫','💑','💐','💌','❤️','🥰'] },
  { group: 'Celebrations',      icons: ['🎉','🍾','🥂','🪩','🎇','🧨','🏮','🪔','🕎','🎖️'] },
  { group: 'Weddings & Babies', icons: ['💒','👰','🤵','💞','🍼','🧷','🛏️','👣','🪺','🤰'] },
  { group: 'Books & Study',     icons: ['📖','🎓','✏️','🖊️','📓','🔬','🔭','🧮','🗒️','📐'] },
  { group: 'Music & Movies',    icons: ['🎹','🥁','🎻','🎤','🎷','🎺','🍿','📺','📀','🎞️'] },
  { group: 'Gaming & Geek',     icons: ['👾','🧙','🐉','⚔️','🛡️','🚀','🛸','🧪','🧬','🦖'] },
  { group: 'Outdoors',          icons: ['🥾','🎣','🏕️','🧭','🚵','🌲','🌅','🔦','🪁','🛶'] },
  { group: 'Tools & DIY',       icons: ['🔧','🔨','🪛','🪚','🧰','⚙️','💡','🔌','🪜','🧵'] },
  { group: 'Cars & Bikes',      icons: ['🚗','🏍️','🚲','🛴','🏎️','🛻','⛽','🛞','🚁','🛵'] },
  { group: 'Weather & Nature',  icons: ['☀️','🌈','❄️','🔥','🌊','🍂','🌙','⚡','🌷','🍄'] },
  { group: 'Animals',           icons: ['🦊','🐻','🐼','🦁','🐸','🦉','🐝','🦋','🐙','🐴'] },
  { group: 'Fruit & Veg',       icons: ['🍎','🍓','🍋','🥑','🥕','🌽','🍇','🍑','🥦','🌶️'] },
  { group: 'Snacks & Sweets',   icons: ['🍪','🍩','🍦','🍬','🥐','🥨','🧀','🍯','🍿','🥜'] },
  { group: 'Drinks',            icons: ['🍺','🍸','🥃','🧋','🥤','🍵','🍹','🧃','🥛','🍶'] },
  { group: 'Cleaning & Admin',  icons: ['🧽','🧺','📦','🔑','💳','📅','📎','🗃️','🛍️','🧾'] },
  { group: 'Symbols',           icons: ['💎','👑','🔮','🧿','🍀','🪄','🏅','🥇','💯','✨'] },
];

const POPULAR_ICONS = ['🎁','🎂','💻','📚','🏠','👗','✈️','🎮','🌿','🧸','🎵','⚽'];

const BROWSE_ICON_GROUPS = WISHLIST_ICON_GROUPS
  .map(g => ({ ...g, icons: g.icons.filter(i => !POPULAR_ICONS.includes(i)) }))
  .filter(g => g.icons.length > 0);

interface IconPickerProps {
  value: string;
  onChange: (icon: string) => void;
}

export function IconPicker({ value, onChange }: IconPickerProps) {
  const [expanded, setExpanded] = useState(false);
  const [search, setSearch] = useState('');

  const filteredGroups = search.trim()
    ? BROWSE_ICON_GROUPS.filter(g =>
        g.group.toLowerCase().includes(search.toLowerCase()) ||
        g.icons.some(i => i === search.trim())
      )
    : BROWSE_ICON_GROUPS;

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-3">
        <span className="text-4xl leading-none select-none flex-shrink-0">{value}</span>
        <div className="flex-1 min-w-0">
          <p className="text-xs text-text-muted mb-1.5">Popular</p>
          <div className="flex flex-wrap gap-1">
            {POPULAR_ICONS.map(icon => (
              <button
                key={icon}
                type="button"
                onClick={() => onChange(icon)}
                className={clsx(
                  'text-xl p-1 rounded-lg transition-all',
                  value === icon
                    ? 'bg-goblin-100 dark:bg-goblin-900/40 ring-2 ring-goblin-500'
                    : 'hover:bg-surface-overlay'
                )}
              >
                {icon}
              </button>
            ))}
          </div>
        </div>
      </div>

      <button
        type="button"
        onClick={() => setExpanded(v => !v)}
        className="text-xs text-text-muted hover:text-text-primary transition-colors flex items-center gap-1"
      >
        <span className={`transition-transform duration-150 ${expanded ? 'rotate-90' : ''}`}>▶</span>
        {expanded ? 'Fewer icons' : 'Browse all icons'}
      </button>

      {expanded && (
        <div className="border border-border rounded-lg p-3 space-y-3 max-h-64 overflow-y-auto">
          <input
            type="text"
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="Search by category (e.g. travel, tech)…"
            className="block w-full rounded-lg border border-border bg-surface-overlay px-3 py-1.5 text-sm text-text-primary placeholder:text-text-muted focus:border-goblin-500 focus:outline-none focus:ring-1 focus:ring-goblin-500"
          />
          {filteredGroups.length === 0 ? (
            <p className="text-xs text-text-muted text-center py-2">No matching categories</p>
          ) : (
            filteredGroups.map(({ group, icons }) => (
              <div key={group}>
                <p className="text-xs font-medium text-text-muted mb-1">{group}</p>
                <div className="flex flex-wrap gap-1">
                  {icons.map(icon => (
                    <button
                      key={icon}
                      type="button"
                      onClick={() => onChange(icon)}
                      className={clsx(
                        'text-xl p-1 rounded-lg transition-all',
                        value === icon
                          ? 'bg-goblin-100 dark:bg-goblin-900/40 ring-2 ring-goblin-500'
                          : 'hover:bg-surface-overlay'
                      )}
                    >
                      {icon}
                    </button>
                  ))}
                </div>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
