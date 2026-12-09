import ItemMenu from './ItemMenu.jsx';
import { useI18n } from '../i18n.jsx';

export default function KbList({ kbs, selected, onSelect, onNew, onEdit, onDelete }) {
	const { t } = useI18n();

	return (
		<aside className="kbs-list">
			<div className="kbs-list-header">
				<h2>{t.kbs.title}</h2>
				<button className="btn btn-primary kbs-new" onClick={onNew}>+ {t.kbs.new}</button>
			</div>
			<ul>
				{kbs.map((kb) => (
					<li key={kb.id} className={'kbs-item' + (kb.id === selected ? ' is-active' : '')}>
						<button className="kbs-open" onClick={() => onSelect(kb.id)}>
							<span className="kbs-name">{kb.name}</span>
							{kb.description && <span className="kbs-desc">{kb.description}</span>}
							<span className="kbs-meta">
								{t.kbs.docs(kb.doc_count ?? 0)}
								{kb.system ? ' · ' + t.kbs.system : ''}
							</span>
						</button>
						<ItemMenu
							label={t.kbs.actions}
							items={[
								{ key: 'edit', label: t.kbs.edit, onSelect: () => onEdit(kb) },
								...(kb.system || kb.id === 'main'
									? []
									: [{ key: 'delete', label: t.kbs.delete, danger: true, confirm: true, onSelect: () => onDelete(kb) }]),
							]}
						/>
					</li>
				))}
			</ul>
		</aside>
	);
}
