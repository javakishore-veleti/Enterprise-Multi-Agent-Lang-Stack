import { Component, input } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

export interface SidebarItem {
  label: string;
  route: string;
  hint: string;
}

/**
 * A section page with its own left navigation. Title and items come from the
 * route's `data` (bound to these inputs by withComponentInputBinding).
 */
@Component({
  selector: 'app-section-layout',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  template: `
    <div class="section">
      <aside class="sidebar" [attr.aria-label]="title() + ' navigation'">
        <p class="sidebar__title">{{ title() }}</p>
        <nav class="sidebar__nav">
          @for (item of items(); track item.route) {
            <a class="sidebar__link" [routerLink]="item.route" routerLinkActive="is-active">
              <span class="sidebar__label">{{ item.label }}</span>
              <span class="sidebar__hint">{{ item.hint }}</span>
            </a>
          }
        </nav>
      </aside>

      <section class="section__main">
        <router-outlet />
      </section>
    </div>
  `,
  styles: `
    .section { display: grid; grid-template-columns: 240px 1fr; gap: 24px; align-items: start; }

    .sidebar {
      position: sticky;
      top: 92px;
      background: linear-gradient(180deg, #0f766e 0%, #115e59 100%);
      border-radius: 14px;
      padding: 18px 12px;
      box-shadow: 0 10px 30px rgba(30, 27, 75, 0.25);

      &__title {
        color: #99f6e4;
        text-transform: uppercase;
        letter-spacing: 0.12em;
        font-size: 0.72rem;
        font-weight: 800;
        padding: 0 10px 12px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.2);
        margin-bottom: 10px;
      }

      &__link {
        display: flex;
        flex-direction: column;
        gap: 2px;
        padding: 12px 12px;
        border-radius: 10px;
        color: #ecfeff;
        text-decoration: none;
        border-left: 4px solid transparent;
        transition: background 0.15s ease;

        &:hover { background: rgba(255, 255, 255, 0.12); }
        &.is-active {
          background: #fff;
          color: #134e4a;
          border-left-color: var(--c-teal-600);
          .sidebar__hint { color: #0f766e; }
        }
        &:focus-visible { outline: 3px solid #5eead4; outline-offset: 2px; }
      }

      &__label { font-weight: 700; font-size: 0.97rem; }
      &__hint { font-size: 0.78rem; color: #99f6e4; }
    }

    @media (max-width: 860px) {
      .section { grid-template-columns: 1fr; }
      .sidebar { position: static; }
      .sidebar__nav { display: flex; gap: 8px; flex-wrap: wrap; }
      .sidebar__link { flex-direction: row; align-items: center; gap: 8px; border-left: none; }
      .sidebar__hint { display: none; }
    }
  `,
})
export class SectionLayout {
  readonly title = input.required<string>();
  readonly items = input.required<SidebarItem[]>();
}
