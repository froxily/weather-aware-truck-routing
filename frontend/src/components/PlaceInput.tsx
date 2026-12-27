import { useEffect, useId, useState } from 'react'

import { searchPlaces } from '../api/client'
import type { Place } from '../api/types'

interface Props {
  label: string
  value: Place | null
  error?: string
  onChange(place: Place | null): void
}

/** A text box that suggests places. The value is only set once a real place is chosen. */
export function PlaceInput({ label, value, error, onChange }: Props) {
  const id = useId()
  const [text, setText] = useState(value?.label ?? '')
  const [results, setResults] = useState<{ text: string; places: Place[] }>({ text: '', places: [] })
  const [active, setActive] = useState(0)
  const [open, setOpen] = useState(false)
  const [message, setMessage] = useState('')

  const searchText = value ? '' : text.trim()
  // Ignore answers to an earlier text, so Enter never picks a place for half a word.
  const places = results.text === searchText ? results.places : []

  useEffect(() => {
    if (searchText.length < 2) return
    const request = new AbortController()
    const timer = setTimeout(async () => {
      try {
        const found = await searchPlaces(searchText, request.signal)
        setResults({ text: searchText, places: found })
        setActive(0)
        setMessage(found.length ? '' : 'No place found. Try a city and state.')
      } catch (problem) {
        if (!request.signal.aborted) setMessage((problem as Error).message)
      }
    }, 220)
    return () => {
      clearTimeout(timer)
      request.abort()
    }
  }, [searchText])

  const choose = (place: Place) => {
    setText(place.label)
    setOpen(false)
    setMessage('')
    onChange(place)
  }

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (!showList) return
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const step = event.key === 'ArrowDown' ? 1 : -1
      setActive((active + step + places.length) % places.length)
    } else if (event.key === 'Enter') {
      event.preventDefault()
      choose(places[active])
    } else if (event.key === 'Escape') {
      setOpen(false)
    }
  }

  const showList = open && !value && searchText.length >= 2 && places.length > 0
  const problem = error ?? message

  return (
    <div className="field place-field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="text"
        role="combobox"
        autoComplete="off"
        spellCheck={false}
        placeholder="City or address"
        value={text}
        aria-expanded={showList}
        aria-controls={`${id}-list`}
        aria-activedescendant={showList ? `${id}-${active}` : undefined}
        aria-invalid={Boolean(error)}
        aria-describedby={problem ? `${id}-problem` : undefined}
        onChange={(event) => {
          setText(event.target.value)
          setOpen(true)
          setMessage('')
          if (value) onChange(null)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => (showList ? choose(places[active]) : setOpen(false))}
        onKeyDown={onKeyDown}
      />
      {showList && (
        <ul id={`${id}-list`} role="listbox" aria-label={`${label} suggestions`}>
          {places.map((place, i) => (
            <li
              key={place.label}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === active}
              onPointerDown={(event) => {
                event.preventDefault() // keep the focus, so the blur handler does not run first
                choose(place)
              }}
              onPointerMove={() => setActive(i)}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
      {problem && (
        <p id={`${id}-problem`} className="field-problem">
          {problem}
        </p>
      )}
    </div>
  )
}
