import React, { useId, useState } from "react";
import { Star } from "lucide-react";
import "./star-rating.css";

export function StarRating({ value, onChange, disabled = false }) {
  const name = useId();
  const [hover, setHover] = useState(null);
  const displayed = hover ?? value;
  const format = (number) => number.toLocaleString("uk-UA");
  return (
    <fieldset className="star-rating" disabled={disabled}>
      <legend>Ваша оцінка</legend>
      <div className="star-rating-row">
        <div className="star-rating-stars" onMouseLeave={() => setHover(null)}>
          {[1, 2, 3, 4, 5].map((star) => (
            <div className="rating-star" key={star}>
              <Star className="rating-star-outline" aria-hidden="true" />
              <span
                className="rating-star-fill"
                style={{
                  width: `${Math.max(0, Math.min(1, displayed - star + 1)) * 100}%`,
                }}
              >
                <Star aria-hidden="true" />
              </span>
              {(star === 1 ? [1] : [star - 0.5, star]).map((rating) => (
                <label
                  key={rating}
                  className={
                    star === 1
                      ? "rating-whole"
                      : rating === star
                        ? "rating-right"
                        : "rating-left"
                  }
                  onMouseEnter={() => !disabled && setHover(rating)}
                  title={`${format(rating)} із 5`}
                >
                  <input
                    type="radio"
                    name={name}
                    value={rating}
                    checked={value === rating}
                    onChange={() => onChange(rating)}
                    aria-label={`${format(rating)} із 5`}
                  />
                </label>
              ))}
            </div>
          ))}
        </div>
        <output aria-live="polite">{format(value)} із 5</output>
      </div>
      <small>
        Обирайте цілу зірку або її половину. Клавіші зі стрілками змінюють
        оцінку на 0,5.
      </small>
    </fieldset>
  );
}
