import React, { useEffect, useId, useRef } from "react";
import { Icon } from "../atom";

export default function DemoUserPicker({ personas, user, onSelect }) {
  const picker = useRef(null);
  const trigger = useRef(null);
  const labelId = useId();
  const valueId = useId();

  useEffect(() => {
    const closeOutside = (event) => {
      const menu = picker.current;
      if (menu?.open && !menu.contains(event.target)) menu.open = false;
    };
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, []);

  const close = () => {
    picker.current.open = false;
    trigger.current.focus();
  };

  const handleKeys = (event) => {
    const menu = picker.current;
    if (event.key === "Escape" && menu.open) {
      event.stopPropagation();
      close();
      return;
    }
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    menu.open = true;
    const options = [...menu.querySelectorAll("button")];
    const current = options.indexOf(event.target);
    let next;
    if (event.key === "Home") next = 0;
    else if (event.key === "End" || (event.key === "ArrowUp" && current < 0)) next = options.length - 1;
    else next = (current + (event.key === "ArrowDown" ? 1 : -1) + options.length) % options.length;
    options[next].focus();
  };

  return (
    <>
      <div className="at-label" id={labelId}>Demo user</div>
      <details className="pd-persona-field" ref={picker} onKeyDown={handleKeys} onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false;
      }}>
        <summary ref={trigger} className="pd-persona" aria-labelledby={`${labelId} ${valueId}`}>
          <span id={valueId}>{user.name}</span>
        </summary>
        <ul className="pd-persona-menu" aria-labelledby={labelId}>
          {personas.map((persona) => {
            const isCurrent = persona.id === user.id;
            return (
              <li key={persona.id}>
                <button type="button" aria-current={isCurrent || undefined}
                  className={`pd-persona-option at-sidebar__item${isCurrent ? " at-sidebar__item--active" : ""}`}
                  onClick={() => { close(); onSelect(persona.id); }}>
                  <span>{persona.name}</span>
                  {isCurrent && <Icon name="check" size={15} />}
                </button>
              </li>
            );
          })}
        </ul>
      </details>
    </>
  );
}
