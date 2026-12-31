// Progressive enhancements for FolioVault UI (Modern Web Guidance patterns)

document.addEventListener('DOMContentLoaded', () => {
  const languageSelect = document.getElementById('site-language');
  if (languageSelect && languageSelect.form) {
    languageSelect.addEventListener('change', () => {
      languageSelect.form.submit();
    });
  }

  const favoriteStorageKey = 'foliovault:favorites:v1';
  const favoriteButtons = document.querySelectorAll('[data-favorite-toggle]');
  const favoriteLink = document.querySelector('[data-favorites-link]');
  const favoriteCount = document.querySelector('[data-favorite-count]');
  const favoriteStatus = document.getElementById('favorite-status');
  const favoritesPage = document.querySelector('[data-favorites-page]');
  let favoriteIds = new Set();
  let canUseFavorites = true;

  if (favoriteButtons.length > 0 || favoriteLink || favoritesPage) {
    try {
      const storedFavorites = window.localStorage.getItem(favoriteStorageKey);
      const parsedFavorites = storedFavorites ? JSON.parse(storedFavorites) : [];
      if (!Array.isArray(parsedFavorites) || parsedFavorites.some((id) => typeof id !== 'string')) {
        throw new TypeError('Saved favorites must be an array of book IDs.');
      }
      favoriteIds = new Set(parsedFavorites);
    } catch (error) {
      canUseFavorites = false;
      console.error('Unable to load saved favorites.', error);
      favoriteButtons.forEach((button) => {
        button.disabled = true;
      });
      if (favoriteStatus) {
        favoriteStatus.textContent = favoriteButtons.length > 0
          ? favoriteButtons[0].dataset.errorMessage
          : favoriteStatus.dataset.errorMessage;
        favoriteStatus.hidden = false;
      }
    }

    const updateFavoriteNavigation = () => {
      if (favoriteCount) {
        favoriteCount.textContent = String(favoriteIds.size);
      }
      if (favoriteLink) {
        const favoriteUrl = new URL(favoriteLink.href);
        if (favoriteIds.size > 0) {
          favoriteUrl.searchParams.set('ids', [...favoriteIds].join(','));
        } else {
          favoriteUrl.searchParams.delete('ids');
        }
        favoriteLink.href = `${favoriteUrl.pathname}${favoriteUrl.search}${favoriteUrl.hash}`;
      }
    };

    const updateFavoritesPage = () => {
      if (!favoritesPage) {
        return;
      }

      const favoritesList = favoritesPage.querySelector('[data-favorites-list]');
      const emptyState = favoritesPage.querySelector('[data-favorites-empty]');
      if (!favoritesList) {
        return;
      }

      favoritesList.querySelectorAll('.book-card[data-book-id]').forEach((card) => {
        if (!favoriteIds.has(card.dataset.bookId)) {
          card.remove();
        }
      });

      const hasFavorites = favoritesList.querySelector('.book-card') !== null;
      favoritesList.hidden = !hasFavorites;
      if (emptyState) {
        emptyState.hidden = hasFavorites;
      }
    };

    updateFavoriteNavigation();

    if (canUseFavorites) {
      const updateFavoriteButton = (button) => {
        const isFavorite = favoriteIds.has(button.dataset.bookId);
        button.setAttribute('aria-pressed', String(isFavorite));
        button.setAttribute(
          'aria-label',
          isFavorite ? button.dataset.removeLabel : button.dataset.addLabel,
        );
      };

      favoriteButtons.forEach((button) => {
        updateFavoriteButton(button);
        button.addEventListener('click', () => {
          const nextFavoriteIds = new Set(favoriteIds);
          const wasFavorite = nextFavoriteIds.has(button.dataset.bookId);
          if (wasFavorite) {
            nextFavoriteIds.delete(button.dataset.bookId);
          } else {
            nextFavoriteIds.add(button.dataset.bookId);
          }

          try {
            window.localStorage.setItem(
              favoriteStorageKey,
              JSON.stringify([...nextFavoriteIds]),
            );
          } catch (error) {
            console.error('Unable to save favorites.', error);
            if (favoriteStatus) {
              favoriteStatus.textContent = button.dataset.errorMessage;
              favoriteStatus.hidden = false;
            }
            return;
          }

          favoriteIds = nextFavoriteIds;
          updateFavoriteButton(button);
          updateFavoriteNavigation();
          if (favoriteStatus) {
            favoriteStatus.textContent = wasFavorite
              ? button.dataset.removedMessage
              : button.dataset.addedMessage;
            favoriteStatus.hidden = false;
          }
          if (wasFavorite && favoritesPage) {
            button.closest('.book-card').remove();
            updateFavoritesPage();
          }
        });
      });

      updateFavoritesPage();
    }
  }

  // 1. Delete confirmation modal (<dialog>)
  const deleteDialog = document.getElementById('delete-confirm-dialog');
  if (deleteDialog) {
    const deleteForm = document.getElementById('delete-confirm-form');
    const deleteTargetName = document.getElementById('delete-target-name');
    const cancelBtn = document.getElementById('delete-cancel-btn');

    for (const trigger of document.querySelectorAll('[data-delete-trigger]')) {
      trigger.addEventListener('click', () => {
        const actionUrl = trigger.getAttribute('data-delete-url');
        const itemName = trigger.getAttribute('data-delete-name') || 'this item';
        if (deleteForm && actionUrl) {
          deleteForm.action = actionUrl;
        }
        if (deleteTargetName) {
          deleteTargetName.textContent = itemName;
        }
        deleteDialog.showModal();
      });
    }

    if (cancelBtn) {
      cancelBtn.addEventListener('click', () => {
        deleteDialog.close('cancel');
      });
    }

    deleteDialog.addEventListener('close', () => {
      deleteDialog.returnValue = '';
    });
  }

  // 2. Password visibility toggle
  const togglePasswordBtn = document.getElementById('toggle-password');
  const passwordInput = document.getElementById('id_password');
  if (togglePasswordBtn && passwordInput) {
    togglePasswordBtn.addEventListener('click', () => {
      const showing = passwordInput.type === 'text';
      passwordInput.type = showing ? 'password' : 'text';
      togglePasswordBtn.setAttribute('aria-pressed', String(!showing));
      togglePasswordBtn.textContent = showing
        ? togglePasswordBtn.dataset.showLabel
        : togglePasswordBtn.dataset.hideLabel;
      togglePasswordBtn.setAttribute(
        'aria-label',
        showing
          ? togglePasswordBtn.dataset.showAriaLabel
          : togglePasswordBtn.dataset.hideAriaLabel,
      );
    });
  }

  // 3. Drag-and-drop PDF dropzone + client-side format check
  const pdfDropzone = document.getElementById('pdf-dropzone');
  const pdfInput = document.getElementById('id_pdf_file');
  const pdfStatus = document.getElementById('pdf-file-status');

  const formatBytes = (bytes) => {
    if (!bytes) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB'];
    let val = bytes;
    let idx = 0;
    while (val >= 1024 && idx < units.length - 1) {
      val /= 1024;
      idx += 1;
    }
    return idx === 0 ? `${val} B` : `${val.toFixed(1)} ${units[idx]}`;
  };

  const updatePdfStatus = (file) => {
    if (!pdfInput || !pdfStatus) return;
    if (!file) {
      pdfStatus.textContent = '';
      pdfInput.setCustomValidity('');
      pdfInput.removeAttribute('aria-invalid');
      return;
    }
    const isPdf = file.name.toLowerCase().endsWith('.pdf') || file.type === 'application/pdf';
    if (!isPdf) {
      const msg = pdfDropzone.getAttribute('data-pdf-type-error');
      pdfInput.setCustomValidity(msg);
      pdfInput.setAttribute('aria-invalid', 'true');
      pdfStatus.textContent = msg;
      pdfStatus.style.color = 'var(--danger)';
      return;
    }
    if (file.size > 100 * 1024 * 1024) {
      const msg = pdfDropzone.getAttribute('data-pdf-size-error');
      pdfInput.setCustomValidity(msg);
      pdfInput.setAttribute('aria-invalid', 'true');
      pdfStatus.textContent = msg;
      pdfStatus.style.color = 'var(--danger)';
      return;
    }
    pdfInput.setCustomValidity('');
    pdfInput.removeAttribute('aria-invalid');
    pdfStatus.style.color = 'var(--accent-hover)';
    pdfStatus.textContent = `${pdfDropzone.getAttribute('data-file-selected-label')} ${file.name} (${formatBytes(file.size)})`;
  };

  if (pdfDropzone && pdfInput) {
    pdfInput.addEventListener('change', () => {
      updatePdfStatus(pdfInput.files && pdfInput.files[0]);
    });

    ['dragenter', 'dragover'].forEach((evtName) => {
      pdfDropzone.addEventListener(evtName, (e) => {
        e.preventDefault();
        pdfDropzone.classList.add('is-dragover');
      });
    });

    ['dragleave', 'drop'].forEach((evtName) => {
      pdfDropzone.addEventListener(evtName, (e) => {
        e.preventDefault();
        pdfDropzone.classList.remove('is-dragover');
      });
    });

    pdfDropzone.addEventListener('drop', (e) => {
      const files = e.dataTransfer && e.dataTransfer.files;
      if (files && files.length > 0) {
        const dt = new DataTransfer();
        dt.items.add(files[0]);
        pdfInput.files = dt.files;
        updatePdfStatus(files[0]);
      }
    });
  }

  // 4. Cover image chooser with drag-and-drop and selected-image preview
  const coverDropzone = document.getElementById('cover-dropzone');
  const coverInput = document.getElementById('id_cover_image');
  const coverPreview = document.getElementById('cover-image-preview');
  const coverStatus = document.getElementById('cover-file-status');
  const originalCoverSrc = coverPreview ? coverPreview.getAttribute('src') : '';
  const originalCoverAlt = coverPreview ? coverPreview.alt : '';
  let coverPreviewUrl = '';

  const resetCoverPreview = () => {
    if (!coverPreview) return;
    if (coverPreviewUrl) URL.revokeObjectURL(coverPreviewUrl);
    coverPreviewUrl = '';
    if (originalCoverSrc) {
      coverPreview.src = originalCoverSrc;
      coverPreview.alt = originalCoverAlt;
      coverPreview.style.display = 'block';
    } else {
      coverPreview.removeAttribute('src');
      coverPreview.style.display = 'none';
    }
  };

  const updateCoverStatus = (file) => {
    if (!coverInput || !coverStatus) return;
    if (!file) {
      coverStatus.textContent = '';
      coverInput.setCustomValidity('');
      coverInput.removeAttribute('aria-invalid');
      resetCoverPreview();
      return;
    }

    const extension = file.name.toLowerCase().slice(file.name.lastIndexOf('.'));
    const allowedExtensions = ['.png', '.jpg', '.jpeg', '.webp'];
    const allowedTypes = ['image/png', 'image/jpeg', 'image/webp'];
    const isImage = allowedExtensions.includes(extension)
      && (!file.type || allowedTypes.includes(file.type));
    if (!isImage) {
      const message = coverDropzone.getAttribute('data-image-type-error');
      coverInput.setCustomValidity(message);
      coverInput.setAttribute('aria-invalid', 'true');
      coverStatus.textContent = message;
      coverStatus.style.color = 'var(--danger)';
      resetCoverPreview();
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      const message = coverDropzone.getAttribute('data-image-size-error');
      coverInput.setCustomValidity(message);
      coverInput.setAttribute('aria-invalid', 'true');
      coverStatus.textContent = message;
      coverStatus.style.color = 'var(--danger)';
      resetCoverPreview();
      return;
    }

    coverInput.setCustomValidity('');
    coverInput.removeAttribute('aria-invalid');
    coverStatus.style.color = 'var(--accent-hover)';
    coverStatus.textContent = `${coverDropzone.getAttribute('data-file-selected-label')} ${file.name} (${formatBytes(file.size)})`;
    if (coverPreview) {
      if (coverPreviewUrl) URL.revokeObjectURL(coverPreviewUrl);
      coverPreviewUrl = URL.createObjectURL(file);
      coverPreview.src = coverPreviewUrl;
      coverPreview.style.display = 'block';
      coverPreview.alt = `Selected cover image: ${file.name}`;
    }
  };

  if (coverDropzone && coverInput) {
    coverInput.addEventListener('change', () => {
      updateCoverStatus(coverInput.files && coverInput.files[0]);
    });

    ['dragenter', 'dragover'].forEach((eventName) => {
      coverDropzone.addEventListener(eventName, (event) => {
        event.preventDefault();
        coverDropzone.classList.add('is-dragover');
      });
    });

    ['dragleave', 'drop'].forEach((eventName) => {
      coverDropzone.addEventListener(eventName, (event) => {
        event.preventDefault();
        coverDropzone.classList.remove('is-dragover');
      });
    });

    coverDropzone.addEventListener('drop', (event) => {
      const files = event.dataTransfer && event.dataTransfer.files;
      if (files && files.length > 0) {
        const dataTransfer = new DataTransfer();
        dataTransfer.items.add(files[0]);
        coverInput.files = dataTransfer.files;
        updateCoverStatus(files[0]);
      }
    });
  }

  // 5. Accessible blur/input/submit validation & double-submit guard on upload form
  const uploadForm = document.getElementById('book-upload-form');
  if (uploadForm) {
    const controls = uploadForm.querySelectorAll('input, select, textarea');
    controls.forEach((control) => {
      control.addEventListener('input', () => {
        if (control.id !== 'id_pdf_file') {
          control.setCustomValidity('');
        }
        if (control.checkValidity()) {
          control.removeAttribute('aria-invalid');
        }
      });
      control.addEventListener('blur', () => {
        if (control.value && !control.checkValidity()) {
          control.setAttribute('aria-invalid', 'true');
        }
      });
    });

    uploadForm.addEventListener('submit', (e) => {
      if (!uploadForm.checkValidity()) {
        e.preventDefault();
        const firstInvalid = uploadForm.querySelector(':invalid');
        if (firstInvalid) {
          firstInvalid.setAttribute('aria-invalid', 'true');
          firstInvalid.focus();
          firstInvalid.reportValidity();
        }
        return;
      }
      const submitBtn = uploadForm.querySelector('button[type="submit"]');
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent = submitBtn.getAttribute('data-submitting-label') || 'Saving...';
      }
    });
  }
});
