import streamlit as st
import wikipedia
import pandas as pd
import json
from pathlib import Path

# --- GLOBAL CONFIG & PERSISTENCE ---
FLAG_THRESHOLD = 3 
MAX_RANDOM_ATTEMPTS = 4
COUNT_DB_FILE = Path("local_counts.json")
FLAGGED_DB_FILE = Path("flagged_for_review.json") 

# --- LOGO CONFIG (CORRECTED EXTENSION) ---
# The file name of your logo. Ensure this file is in the same directory.
LOGO_FILE = "logo.png" 

# --- LANGUAGE CONFIG ---
LANGUAGE_MAP = {
    "English": "en",
    "Hindi": "hi",
    "Tamil": "ta",
    "Malayalam": "ml",
    "Telugu": "te",
    "Marathi": "mr",
    "Bengali": "bn",
    "Gujarati": "gu",
    "Spanish": "es",
    "French": "fr",
    "Arabic": "ar",
    "Japanese": "ja",
    "Portuguese": "pt",
}

# --- 1. Database Persistence Functions (Unchanged) ---

def load_count_data():
    """Loads count data from the local COUNT JSON file."""
    if not COUNT_DB_FILE.exists():
        return {"counts": {}}
    
    with open(COUNT_DB_FILE, 'r') as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return {"counts": {}}

def save_count_data(data):
    """Saves count data to the local COUNT JSON file."""
    with open(COUNT_DB_FILE, 'w') as f:
        json.dump(data, f, indent=4)

def load_flagged_data():
    """Loads flagged data from the local FLAGGED JSON file."""
    if not FLAGGED_DB_FILE.exists():
        return {"flagged": {}}
    
    with open(FLAGGED_DB_FILE, 'r') as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return {"flagged": {}}

def save_flagged_data(data):
    """Saves flagged data to the local FLAGGED JSON file."""
    with open(FLAGGED_DB_FILE, 'w') as f:
        json.dump(data, f, indent=4)


def initialize_db_files():
    """Ensures both data files exist and are initialized."""
    if not COUNT_DB_FILE.exists():
        save_count_data({"counts": {}})
    if not FLAGGED_DB_FILE.exists():
        save_flagged_data({"flagged": {}})


def record_flag(image_url, article_title):
    """
    Increments flag count. If threshold is met, moves item to flagged file.
    If already in flagged file, updates count there.
    """
    count_data = load_count_data()
    flagged_data = load_flagged_data()
    
    counts = count_data['counts']
    flagged = flagged_data['flagged']
    key = f"{image_url}|{article_title}"

    threshold_met = False
    wiki_post_message = None
    current_lang_code = LANGUAGE_MAP.get(st.session_state.selected_lang, 'en')
    
    # --- CONTINUOUS FLAGGING LOGIC ---
    
    if key in flagged:
        # CASE 1: Image is already in the review queue. Just increment the count.
        flagged[key]["flags"] += 1
        current_flags = flagged[key]["flags"]
        save_flagged_data(flagged_data)
        
        return current_flags, True, "Updated flag count on existing review item."
    
    # CASE 2: Image is not in the review queue. Check the count file (pre-threshold).
    if key not in counts:
        counts[key] = {"url": image_url, "article": article_title, "flags": 0}

    counts[key]["flags"] += 1
    current_flags = counts[key]["flags"]

    # 3. Check Threshold and MOVE to separate flagged file if met
    if current_flags >= FLAG_THRESHOLD:
        threshold_met = True
        
        # Move the item (pop from counts, add to flagged)
        item = counts.pop(key)
        item["status"] = "PENDING_WIKI_DISCUSSION"
        item["lang_code"] = current_lang_code # Save the language code!
        flagged[key] = item
        
        image_filename = image_url.split('/')[-1]
        wiki_post_message = (
            f"Image '{image_filename}' from [[{article_title}]] "
            f"has been flagged {FLAG_THRESHOLD} times and moved to review queue."
        )

    # 4. Save both files
    save_count_data(count_data)
    save_flagged_data(flagged_data)
    
    return current_flags, threshold_met, wiki_post_message

# --- 2. Page Config & CSS (Unchanged) ---
st.set_page_config(page_title="Wikichithra Infinite", page_icon="∞", layout="wide")

st.markdown(
f"""
<style>
    /* General Styles */
    .article-box {{
        height: 650px;
        overflow-y: auto;
        padding: 25px;
        /* Black background and white text */
        background-color: #000000; 
        color: #FFFFFF;
        border: 1px solid #e0e0e0;
        border-radius: 12px;
        line-height: 1.6;
    }}
    .image-card {{
        background-color: white;
        padding: 15px;
        border-radius: 12px;
        box-shadow: 0 4px 12px rgba(0,0,0,0.08);
        text-align: center;
        margin-bottom: 20px;
        border: 1px solid #eee;
    }}
    .stTabs [data-baseweb="tab-list"] button {{
        font-size: 18px;
        font-weight: bold;
    }}
</style>
""", unsafe_allow_html=True)

# --- 3. Logic Functions (Unchanged) ---

def load_wiki_data(page_title):
    """Fetches images and text. Returns None if failed."""
    try:
        page = wikipedia.page(page_title, auto_suggest=False)
        return {
            "images": [img for img in page.images if not img.endswith(('.svg', '.ogg')) and 'commons' in img],
            "content": page.content,
            "title": page.title,
            "url": page.url
        }
    except (wikipedia.DisambiguationError, wikipedia.PageError):
        return None
    except Exception:
        return None

def start_new_session(article_title):
    """Resets state and loads a specific article."""
    lang_code = LANGUAGE_MAP.get(st.session_state.selected_lang, 'en')
    wikipedia.set_lang(lang_code)
    
    with st.spinner(f"Loading '{article_title}' in {st.session_state.selected_lang}..."):
        data = load_wiki_data(article_title)
        
        if data and data['images']:
            st.session_state.images = data['images']
            st.session_state.article_text = data['content']
            st.session_state.article_title = data['title']
            st.session_state.index = 0
            st.session_state.results = []
            st.session_state.tab = "Flagging"
            st.rerun()
        else:
            st.error(f"Could not load '{article_title}' in {st.session_state.selected_lang}. The article may not exist, or it contains no usable images.")

def start_random_session():
    """
    Finds a random article in the selected language that has images. 
    Tries MAX_RANDOM_ATTEMPTS times and fails silently.
    """
    
    lang_code = LANGUAGE_MAP.get(st.session_state.selected_lang, 'en')
    wikipedia.set_lang(lang_code)
    
    with st.spinner(f"Hunting for random article in {st.session_state.selected_lang} (Checking {MAX_RANDOM_ATTEMPTS} pages)..."):
        
        attempts = 0
        while attempts < MAX_RANDOM_ATTEMPTS: 
            try:
                random_title = wikipedia.random() 
                data = load_wiki_data(random_title)
                
                if data and len(data['images']) > 0:
                    st.session_state.images = data['images']
                    st.session_state.article_text = data['content']
                    st.session_state.article_title = data['title']
                    st.session_state.index = 0
                    st.session_state.results = []
                    st.session_state.tab = "Flagging"
                    st.rerun()
                    return
            except:
                pass 
            attempts += 1

        pass # Fail silently


def handle_unrelated_click(current_url, article_title):
    flags, threshold_met, message = record_flag(current_url, article_title)
    st.session_state.results.append({'url': current_url, 'status': 'Unrelated', 'flags': flags})
    
    if threshold_met:
        if 'Updated flag count' in message:
             st.error(f"Image already in **Review Queue**; flag count updated to **{flags}**.")
        else:
            st.success(f"🚨 **THRESHOLD REACHED!** Flagged image moved to the database for discussion. {message}")
    else:
        st.info(f"Flag recorded. Total flags for this image: **{flags}** (Threshold: {FLAG_THRESHOLD})")
        
    st.session_state.index += 1
    st.rerun()

def handle_related_click(current_url):
    st.session_state.results.append({'url': current_url, 'status': 'Related', 'flags': 0})
    st.session_state.index += 1
    st.rerun()

def handle_skip_click():
    """Handles skipping the current image without recording any result."""
    st.session_state.index += 1
    st.rerun()

# --- 4. Sidebar (Warning Removed) ---
with st.sidebar:
    
    # --- LOGO DISPLAY: Using native st.image and fixed width ---
    if Path(LOGO_FILE).exists():
        try:
            # Replaced use_column_width=True with width=300 (or similar pixel value)
            st.image(str(Path(LOGO_FILE)), width=300) 
        except Exception as e:
            st.warning(f"Error loading logo: {e}")
            st.header("Wikichithra")
    else:
        st.header("Wikichithra")
    # --- END LOGO DISPLAY ---
    
    st.header("Search & Start")
    
    st.session_state.selected_lang = st.selectbox(
        "Select Language", 
        options=list(LANGUAGE_MAP.keys()),
        index=0
    )
    
    st.markdown("---")
    
    query = st.text_input("Topic Search", placeholder=f"e.g. Glaciers (in {st.session_state.selected_lang})")
    
    if query:
        try:
            wikipedia.set_lang(LANGUAGE_MAP.get(st.session_state.selected_lang, 'en'))
            results = wikipedia.search(query)
            if results:
                selected_page = st.selectbox("Select Article", results)
                if st.button("🚀 Load Article", type="primary"):
                    start_new_session(selected_page)
            else:
                st.warning(f"No search results found for '{query}' in {st.session_state.selected_lang}.")
        except Exception:
            st.error(f"An error occurred while searching Wikipedia in {st.session_state.selected_lang}.")
            
    st.markdown("---")
    
    st.markdown("### Feeling lucky?")
    if st.button(f"🎲 Load Random Article in {st.session_state.selected_lang}", use_container_width=True):
        start_random_session()

    st.markdown("---")
    st.caption(f"Flagging Threshold: {FLAG_THRESHOLD}")
    st.caption(f"Count File: {COUNT_DB_FILE.name}")
    st.caption(f"Flagged Review File: {FLAGGED_DB_FILE.name}")


# --- 5. Main App Layout and States ---

# Init State
if 'images' not in st.session_state:
    st.session_state.images = []
    st.session_state.article_text = ""
    st.session_state.tab = "Flagging"
    st.session_state.index = 0
    st.session_state.results = []
    st.session_state.selected_lang = "English"
    
# Initialize database files on startup
initialize_db_files()

st.title("Wikichithra ")

tab_flagger, tab_summary, tab_flagged = st.tabs(["Flagging", "Session Summary", "Flagged Database"])

# --- TAB 1: Flagging View ---
with tab_flagger:
    
    if not st.session_state.images:
        st.info("👈 Use the sidebar to Select a Language, Search or click 'Random Article' to begin verification.")

    elif st.session_state.index < len(st.session_state.images):
        
        col_text, col_flagger = st.columns([1.2, 1])
        
        with col_text:
            st.subheader(f"📄 {st.session_state.article_title}")
            st.markdown(f'<div class="article-box">{st.session_state.article_text.replace(chr(10), "<br><br>")}</div>', unsafe_allow_html=True)

        with col_flagger:
            st.subheader("🖼 Evaluate Image")
            curr = st.session_state.index + 1
            total = len(st.session_state.images)
            st.progress(st.session_state.index / total, text=f"Image {curr} of {total}")

            current_url = st.session_state.images[st.session_state.index]
            st.markdown('<div class="image-card">', unsafe_allow_html=True)
            try:
                st.image(current_url, use_container_width=True)
            except:
                st.error("Could not display image URL.")
            st.markdown('</div>', unsafe_allow_html=True)

            c1, c2, c3 = st.columns(3)
            with c1:
                st.button("❌ Unrelated (Flag)", use_container_width=True, on_click=handle_unrelated_click, args=(current_url, st.session_state.article_title))
            with c2:
                st.button("✅ Related (Keep)", use_container_width=True, type="primary", on_click=handle_related_click, args=(current_url,))
            with c3:
                st.button("⏩ Skip (Unsure)", use_container_width=True, on_click=handle_skip_click)
            
            # Show current flags status
            count_data = load_count_data() 
            flagged_data = load_flagged_data()
            key = f"{current_url}|{st.session_state.article_title}"

            if key in count_data['counts']:
                st.warning(f"This image has **{count_data['counts'][key]['flags']}** flags already (Pre-Threshold).")
            elif key in flagged_data['flagged']:
                 st.error(f"This image is already in the **Review Queue** with **{flagged_data['flagged'][key]['flags']}** total flags.")


    else:
        st.balloons()
        st.title("✅ Article Complete")
        st.info(f"You finished reviewing all {len(st.session_state.results)} images for '{st.session_state.article_title}'.")
        
        col_next, col_dummy = st.columns([1, 2])
        with col_next:
            if st.button(f"➡ Next Random Article in {st.session_state.selected_lang}", type="primary", use_container_width=True):
                start_random_session()

# --- TAB 2: Session Summary View ---
with tab_summary:
    if st.session_state.results:
        st.header("Results for Current Article")
        df = pd.DataFrame(st.session_state.results)
        
        st.metric(label="Total Images Reviewed", value=len(df))
        st.metric(label="✅ Kept (Related)", value=len(df[df['status'] == 'Related']))
        st.metric(label="❌ Flagged (Unrelated)", value=len(df[df['status'] == 'Unrelated']))
        
        st.markdown("### Detailed Log")
        st.dataframe(df, use_container_width=True)
    else:
        st.info("No images have been reviewed in this session yet.")

# --- TAB 3: Flagged Database View ---
with tab_flagged:
    st.header("🚨 Images Pending Wikipedia Review")
    st.caption("These articles contain one or more images that have reached the flag threshold and require manual review.")
    
    flagged_data = load_flagged_data()
    flagged_list = list(flagged_data['flagged'].values())
    
    if flagged_list:
        # 1. Group the flagged images by Article Title
        article_groups = {}
        for item in flagged_list:
            article_title = item['article']
            if article_title not in article_groups:
                article_groups[article_title] = {
                    'article_data': item,
                    'images': []
                }
            article_groups[article_title]['images'].append(item)

        # 2. Sort the articles to show the most recently flagged (highest flag count) at the top
        sorted_articles = sorted(
            article_groups.items(),
            key=lambda x: max(img['flags'] for img in x[1]['images']),
            reverse=True
        )

        st.markdown("---")

        # 3. Display the Structured Review Queue
        for article_title, group_data in sorted_articles:
            
            first_item = group_data['article_data']
            images_in_group = group_data['images']
            original_lang_code = first_item.get('lang_code', 'en') 
            
            # --- Display Article Link and Summary ---
            st.markdown(
                f"## 📄 [{article_title}]"
                f"(https://{original_lang_code}.wikipedia.org/wiki/{article_title.replace(' ', '_')})"
            )
            
            st.markdown(
                f"**Original Language:** `{original_lang_code.upper()}` | "
                f"**Flagged Images:** {len(images_in_group)} | "
                f"**Status:** {first_item['status'].replace('_', ' ')}"
            )

            # --- Display Flagged Images List (Structured) ---
            st.markdown("### Flagged Images in This Article:")
            
            for idx, img in enumerate(images_in_group):
                img_filename = img['url'].split('/')[-1]
                st.markdown(
                    f"* **Image {idx+1}:** `{img_filename}` "
                    f"(Total Flags: **{img['flags']}**)"
                )
                
            st.markdown("---")
            
    else:
        st.success("No articles have reached the flagging threshold yet. Keep flagging!")