import { useState, useEffect } from 'react';
import '../settings.css';

export default function SettingsPage({ sections }) {
	const defaultKey = sections.length > 0 ? sections[0].key : null;
	const saved = localStorage.getItem('kit.settings.tab');
	const initial = sections.some((s) => s.key === saved) ? saved : defaultKey;
	const [active, setActive] = useState(initial);

	useEffect(() => {
		localStorage.setItem('kit.settings.tab', active);
	}, [active]);

	const current = sections.find((s) => s.key === active) ?? sections[0];

	return (
		<div>
			<div className="set-tabs" role="tablist">
				{sections.map((s) => (
					<button
						key={s.key}
						role="tab"
						aria-selected={s.key === active}
						className={'set-tab' + (s.key === active ? ' is-active' : '')}
						onClick={() => setActive(s.key)}
					>
						{s.label}
					</button>
				))}
			</div>
			<section className="set-panel">
				{current.render()}
			</section>
		</div>
	);
}
