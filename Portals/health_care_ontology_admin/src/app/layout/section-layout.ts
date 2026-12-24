import { Component, input } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

/**
 * A sidebar entry. A link has a `route`. A group has no route and renders as a
 * non-clickable heading with its `children` (links) indented below it.
 */
export interface SidebarItem {
  label: string;
  route?: string;
  hint: string;
  /** Links, or sub-groups (one more level) of links. */
  children?: SidebarItem[];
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
          @for (item of items(); track item.label) {
            @if (item.route) {
              <a class="sidebar__link" [routerLink]="item.route" routerLinkActive="is-active">
                <span class="sidebar__label">{{ item.label }}</span>
                <span class="sidebar__hint">{{ item.hint }}</span>
              </a>
            } @else {
              <div class="sidebar__group">
                <p class="sidebar__group-title">{{ item.label }}</p>
                <span class="sidebar__group-hint">{{ item.hint }}</span>
                @for (child of item.children ?? []; track child.label) {
                  @if (child.route) {
                    <a class="sidebar__link sidebar__link--child" [routerLink]="child.route" routerLinkActive="is-active">
                      <span class="sidebar__label">{{ child.label }}</span>
                      <span class="sidebar__hint">{{ child.hint }}</span>
                    </a>
                  } @else {
                    <div class="sidebar__subgroup">
                      <p class="sidebar__subgroup-title">{{ child.label }}</p>
                      @for (leaf of child.children ?? []; track leaf.route) {
                        <a class="sidebar__link sidebar__link--child" [routerLink]="leaf.route" routerLinkActive="is-active">
                          <span class="sidebar__label">{{ leaf.label }}</span>
                          <span class="sidebar__hint">{{ leaf.hint }}</span>
                        </a>
                      }
                    </div>
                  }
                }
              </div>
            }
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

      &__link--child { margin-left: 16px; padding: 10px 12px; }

      &__group { display: grid; gap: 2px; margin-top: 8px; padding-top: 10px; border-top: 1px solid rgba(255, 255, 255, 0.2); }
      &__group-title { color: #ecfeff; font-weight: 800; font-size: 0.95rem; padding: 6px 12px 0; }
      &__group-hint { color: #99f6e4; font-size: 0.78rem; padding: 0 12px 4px; }
      &__subgroup { display: grid; gap: 2px; margin: 6px 0 2px 8px; }
      &__subgroup-title { color: #ccfbf1; font-weight: 700; font-size: 0.84rem; padding: 6px 12px 2px; border-left: 2px solid rgba(153, 246, 228, 0.5); }

      &__label { font-weight: 700; font-size: 0.97rem; }
      &__hint { font-size: 0.78rem; color: #99f6e4; }
    }

    @media (max-width: 860px) {
      .section { grid-template-columns: 1fr; }
      .sidebar { position: static; }
      .sidebar__nav { display: flex; gap: 8px; flex-wrap: wrap; }
      .sidebar__link { flex-direction: row; align-items: center; gap: 8px; border-left: none; }
      .sidebar__link--child { margin-left: 0; }
      .sidebar__group, .sidebar__subgroup { display: contents; }
      .sidebar__group-title, .sidebar__group-hint, .sidebar__subgroup-title { display: none; }
      .sidebar__hint { display: none; }
    }
  `,
})
export class SectionLayout {
  readonly title = input.required<string>();
  readonly items = input.required<SidebarItem[]>();
}
