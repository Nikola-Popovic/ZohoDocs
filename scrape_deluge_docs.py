#!/usr/bin/env python3
"""
Script to scrape Zoho Deluge documentation from https://www.zoho.com/deluge/help/
"""

import os
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse
from html2text import HTML2Text
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup


def sanitize_filename(title):
    """Convert HTML title to a safe filename."""
    # Remove HTML tags if any
    title = re.sub(r'<[^>]+>', '', title)
    # Replace invalid filename characters
    title = re.sub(r'[<>:"/\\|?*]', '-', title)
    # Remove leading/trailing spaces and dots
    title = title.strip('. ')
    # Replace multiple spaces/hyphens with single hyphen
    title = re.sub(r'[\s\-]+', '-', title)
    # Limit length
    if len(title) > 200:
        title = title[:200]
    return title or 'untitled'


def extract_help_links(page, base_url):
    """Extract all help links from the help-menu-panel with hierarchy information."""
    print("Extracting help links from the menu panel...")
    
    # Wait for the menu panel to be visible
    page.wait_for_selector('.help-menu-panel', timeout=10000)
    
    # Expand all collapsible sections by clicking on them
    # Look for elements that might be collapsible (buttons, links with + icon, etc.)
    collapsible_selectors = [
        '.help-menu-panel button',
        '.help-menu-panel [aria-expanded="false"]',
        '.help-menu-panel .collapsible',
        '.help-menu-panel summary',
    ]
    
    for selector in collapsible_selectors:
        try:
            elements = page.query_selector_all(selector)
            for element in elements:
                try:
                    # Click to expand if not already expanded
                    if element.get_attribute('aria-expanded') == 'false':
                        element.click()
                        time.sleep(0.2)  # Small delay for animation
                except:
                    pass
        except:
            pass
    
    # Give a moment for all sections to expand
    time.sleep(1)
    
    # Get the HTML content
    html = page.content()
    soup = BeautifulSoup(html, 'html.parser')
    
    # Find the help-menu-panel
    menu_panel = soup.find(class_='help-menu-panel')
    if not menu_panel:
        print("Warning: help-menu-panel not found")
        return []
    
    # Extract links with hierarchy information by traversing in order
    links = []
    seen_urls = set()
    index = 0
    
    def traverse_and_collect(element, parent_stack=None):
        """Recursively traverse menu and collect links with parent context."""
        nonlocal index
        
        if parent_stack is None:
            parent_stack = []
        
        if element is None or not hasattr(element, 'name'):
            return
        
        # Check for summary elements (details/summary pattern)
        if element.name == 'summary':
            current_parent = element.get_text(strip=True)
            if current_parent:
                new_parent_stack = parent_stack + [sanitize_filename(current_parent)]
            else:
                new_parent_stack = parent_stack
        # Check for list items that might be parent sections
        elif element.name == 'li':
            # Check if this li has a nested ul (indicating it's a parent)
            nested_ul = element.find('ul', recursive=False)
            new_parent_stack = parent_stack
            
            if nested_ul:
                # Look for a link in this li that could be the parent
                parent_link = element.find('a', href=True, recursive=False)
                if parent_link and '/help' in parent_link.get('href', ''):
                    current_parent = parent_link.get_text(strip=True)
                    if current_parent:
                        # Store parent info, but don't add to stack yet
                        # We'll add it when processing the nested ul
                        new_parent_stack = parent_stack
        else:
            new_parent_stack = parent_stack
        
        # Check if this element is a link
        if element.name == 'a' and element.get('href'):
            href = element.get('href', '')
            if '/help' in href:
                full_url = urljoin(base_url, href)
                
                # Skip duplicates
                if full_url not in seen_urls:
                    seen_urls.add(full_url)
                    link_text = element.get_text(strip=True)
                    # Use current parent_stack
                    parent_path = '/'.join(parent_stack) if parent_stack else None
                    
                    links.append({
                        'index': index,
                        'url': full_url,
                        'text': link_text,
                        'parent_path': parent_path,
                    })
                    index += 1
                    # Don't process children of a link element itself
                    return
        
        # Check if this is a nested ul inside an li with a parent link
        if element.name == 'ul':
            parent_li = element.parent
            if parent_li and parent_li.name == 'li':
                parent_link = parent_li.find('a', href=True, recursive=False)
                if parent_link and '/help' in parent_link.get('href', ''):
                    parent_text = parent_link.get_text(strip=True)
                    if parent_text:
                        # Add parent link to stack for nested items
                        new_parent_stack = parent_stack + [sanitize_filename(parent_text)]
        
        # Recursively process children with updated parent stack
        for child in element.children:
            if hasattr(child, 'name') and child.name:
                traverse_and_collect(child, new_parent_stack)
    
    # Start traversal from menu panel
    traverse_and_collect(menu_panel)
    
    print(f"Found {len(links)} unique help links with hierarchy")
    return links


def extract_content(page, url):
    """Extract content from help-content-inner-wrap."""
    try:
        page.goto(url, wait_until='networkidle', timeout=30000)
        page.wait_for_selector('.help-content-inner-wrap', timeout=10000)
        
        # Get the page title
        title = page.title()
        
        # Get the HTML content
        html = page.content()
        soup = BeautifulSoup(html, 'html.parser')
        
        # Find the help-content-inner-wrap
        content_wrap = soup.find(class_='help-content-inner-wrap')
        if not content_wrap:
            print(f"Warning: help-content-inner-wrap not found for {url}")
            return None, title
        
        # Convert to markdown
        h = HTML2Text()
        h.ignore_links = False
        h.ignore_images = False
        h.body_width = 0  # Don't wrap lines
        h.unicode_snob = True
        h.mark_code = True
        
        markdown_content = h.handle(str(content_wrap))
        
        # Add title at the top
        markdown_with_title = f"# {title}\n\n{markdown_content}"
        
        return markdown_with_title, title
    except Exception as e:
        print(f"Error extracting content from {url}: {e}")
        return None, None


def main():
    base_url = "https://www.zoho.com/deluge/help/"
    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)
    
    print(f"Starting scrape of {base_url}")
    print(f"Output directory: {output_dir.absolute()}")
    
    with sync_playwright() as p:
        # Launch browser
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        
        try:
            # Load the main help page
            print(f"Loading {base_url}...")
            page.goto(base_url, wait_until='networkidle', timeout=30000)
            
            # Extract all help links
            help_links = extract_help_links(page, base_url)
            
            if not help_links:
                print("No help links found. Exiting.")
                return
            
            # Process each link
            total = len(help_links)
            for link_info in help_links:
                idx = link_info['index'] + 1
                url = link_info['url']
                link_text = link_info['text']
                parent_path = link_info['parent_path']
                
                print(f"\n[{idx}/{total}] Processing: {link_text}")
                print(f"  URL: {url}")
                if parent_path:
                    print(f"  Parent: {parent_path}")
                
                markdown_content, title = extract_content(page, url)
                
                if markdown_content and title:
                    # Create filename from title with index prefix
                    filename = sanitize_filename(title)
                    filename_with_index = f"{link_info['index']:03d}__{filename}"
                    
                    # Create folder structure based on parent path
                    if parent_path:
                        folder_path = output_dir / parent_path
                        folder_path.mkdir(parents=True, exist_ok=True)
                        filepath = folder_path / f"{filename_with_index}.md"
                    else:
                        filepath = output_dir / f"{filename_with_index}.md"
                    
                    # Save to file
                    with open(filepath, 'w', encoding='utf-8') as f:
                        f.write(markdown_content)
                    
                    print(f"  ✓ Saved to: {filepath}")
                else:
                    print(f"  ✗ Failed to extract content")
                
                # Small delay between requests to be respectful
                time.sleep(0.5)
        
        finally:
            browser.close()
    
    print(f"\n✓ Scraping complete! Files saved to {output_dir.absolute()}")


if __name__ == "__main__":
    main()
