import discord
from discord import app_commands
from discord.ext import commands
import asyncio
import re
import time
import logging
from lang.lang_utils import t
from services.version_service import get_current_version

logger = logging.getLogger('discord_bot')

# Max attachment size for Discord upload (25 MB)
MAX_ATTACHMENT_SIZE = 25 * 1024 * 1024


class Forward_slash(commands.Cog):
    def __init__(self, client):
        self.client = client

    # --- Helpers ---

    async def get_or_create_webhook(self, channel):
        """Finds an existing bot webhook in the channel or creates one."""
        try:
            webhooks = await channel.webhooks()
            for wh in webhooks:
                if wh.user == self.client.user:
                    return wh
            return await channel.create_webhook(name="ForwardBot")
        except discord.Forbidden:
            return None

    async def resolve_channel(self, destination_str):
        """Resolves a channel from a #mention or raw ID string."""
        match = re.match(r'<#(\d+)>|^(\d+)$', destination_str.strip())
        if not match:
            return None
        channel_id = int(match.group(1) or match.group(2))
        channel = self.client.get_channel(channel_id)
        if not channel:
            try:
                channel = await self.client.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden):
                return None
        return channel

    async def send_via_webhook(self, webhook, message, guild_id=None):
        """Sends a message via webhook preserving original author identity.
        Returns True if sent, False if failed."""
        try:
            # Filter attachments by size
            files = []
            skipped = 0
            for a in message.attachments:
                if a.size <= MAX_ATTACHMENT_SIZE:
                    try:
                        files.append(await a.to_file())
                    except Exception:
                        skipped += 1
                else:
                    skipped += 1

            content = message.content if message.content else None
            
            # Prevent Discord "Cannot send an empty message" error
            if not content and not message.embeds and not files:
                if message.stickers:
                    content = "*[Sticker]*"
                elif message.type != discord.MessageType.default:
                    content = f"*[System message: {message.type.name}]*"
                else:
                    content = "*[Empty]*"

            await webhook.send(
                content=content,
                username=message.author.display_name,
                avatar_url=message.author.display_avatar.url if message.author.display_avatar else None,
                embeds=message.embeds if message.embeds else [],
                files=files if files else discord.utils.MISSING,
            )
            return True, skipped
        except Exception as e:
            logger.error(f"Webhook send error: {e}")
            return False, 0

    def format_eta(self, elapsed_seconds, copied, total):
        """Calculates and formats the ETA string."""
        if copied == 0 or total == 0:
            return "..."
        rate = copied / elapsed_seconds if elapsed_seconds > 0 else 0
        if rate == 0:
            return "..."
        remaining = (total - copied) / rate
        if remaining < 60:
            return f"{int(remaining)}s"
        elif remaining < 3600:
            return f"{int(remaining // 60)}m {int(remaining % 60)}s"
        else:
            return f"{int(remaining // 3600)}h {int((remaining % 3600) // 60)}m"

    # --- Commands ---

    @app_commands.command(name="copychannel", description="Copy all messages from a channel to another")
    @app_commands.describe(
        source="Source: #channel mention or channel ID (cross-server)",
        destination="Destination: #channel mention or channel ID (cross-server)",
        after_message="Optional: message ID to resume copying after (for interrupted copies)"
    )
    @app_commands.default_permissions(administrator=True)
    async def copychannel(self, interaction: discord.Interaction, source: str, destination: str, after_message: str = None):
        """Copy all messages from a source channel to a destination channel."""
        guild_id = interaction.guild.id if interaction.guild else None

        # Permission check
        if not interaction.user.guild_permissions.administrator:
            embed = discord.Embed(title=t('fwd_error_title', guild_id=guild_id), description=t('fwd_perm_error', guild_id=guild_id), color=discord.Color.red())
            return await interaction.response.send_message(embed=embed, ephemeral=True)

        await interaction.response.defer(ephemeral=False)

        # Resolve source channel
        source_channel = await self.resolve_channel(source)
        if not source_channel:
            embed = discord.Embed(title=t('fwd_error_title', guild_id=guild_id), description=t('fwd_dest_not_found', guild_id=guild_id), color=discord.Color.red())
            embed.description = "Source channel not found." # Temp English string, can be translated later if needed
            embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
            return await interaction.followup.send(embed=embed, ephemeral=True)

        if not isinstance(source_channel, discord.TextChannel):
            embed = discord.Embed(title=t('fwd_error_title', guild_id=guild_id), description=t('fwd_dest_not_text', guild_id=guild_id), color=discord.Color.red())
            embed.description = "Source is not a text channel."
            embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
            return await interaction.followup.send(embed=embed, ephemeral=True)

        # Resolve destination channel
        dest_channel = await self.resolve_channel(destination)
        if not dest_channel:
            embed = discord.Embed(title=t('fwd_error_title', guild_id=guild_id), description=t('fwd_dest_not_found', guild_id=guild_id), color=discord.Color.red())
            embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
            return await interaction.followup.send(embed=embed, ephemeral=True)

        if not isinstance(dest_channel, discord.TextChannel):
            embed = discord.Embed(title=t('fwd_error_title', guild_id=guild_id), description=t('fwd_dest_not_text', guild_id=guild_id), color=discord.Color.red())
            embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
            return await interaction.followup.send(embed=embed, ephemeral=True)

        # Same channel check
        if source_channel.id == dest_channel.id:
            embed = discord.Embed(title=t('fwd_error_title', guild_id=guild_id), description=t('fwd_same_channel', guild_id=guild_id), color=discord.Color.red())
            embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
            return await interaction.followup.send(embed=embed, ephemeral=True)

        # Check source permissions
        bot_member = source_channel.guild.get_member(self.client.user.id)
        if not bot_member or not source_channel.permissions_for(bot_member).read_message_history:
            embed = discord.Embed(title=t('fwd_error_title', guild_id=guild_id), description=t('fwd_error_no_perms_source', guild_id=guild_id), color=discord.Color.red())
            embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
            return await interaction.followup.send(embed=embed, ephemeral=True)

        # Resolve after_message for resume
        after_obj = None
        if after_message:
            try:
                after_id = int(after_message)
                after_obj = discord.Object(id=after_id)
            except ValueError:
                embed = discord.Embed(title=t('fwd_error_title', guild_id=guild_id), description=t('fwd_invalid_msg_id', guild_id=guild_id), color=discord.Color.red())
                embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
                return await interaction.followup.send(embed=embed, ephemeral=True)

        # Send starting embed
        start_embed = discord.Embed(
            title=t('fwd_starting_title', guild_id=guild_id),
            description=t('fwd_starting_desc', source=source_channel.mention, dest=dest_channel.mention, guild_id=guild_id),
            color=discord.Color.blue()
        )
        if after_message:
            start_embed.add_field(name="", value=t('fwd_resume_notice', id=after_message, guild_id=guild_id), inline=False)
        start_embed.set_author(name=t('help_requested_by', user=interaction.user.name, guild_id=guild_id), icon_url=interaction.user.display_avatar.url)
        start_embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
        progress_msg = await interaction.followup.send(embed=start_embed)

        total_messages = 0
        async for msg in source_channel.history(limit=None, after=after_obj, oldest_first=True):
            if msg.is_system() or msg.author == self.client.user:
                continue
            total_messages += 1

        if total_messages == 0:
            embed = discord.Embed(title=t('fwd_error_title', guild_id=guild_id), description=t('fwd_no_messages', channel=source_channel.mention, guild_id=guild_id), color=discord.Color.orange())
            embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
            return await progress_msg.edit(embed=embed)

        # Smart update interval based on total messages to avoid rate limits while remaining responsive
        if total_messages < 50:
            update_interval = 1   # Update EVERY message for small tests
        elif total_messages < 200:
            update_interval = 5
        elif total_messages < 1000:
            update_interval = 15
        else:
            update_interval = 30

        # Get or create webhook for fallback
        webhook = await self.get_or_create_webhook(dest_channel)

        # Iterate and copy
        copied = 0
        copied_webhook = 0
        skipped_bot = 0
        skipped_system = 0
        skipped_attachments = 0
        last_msg_id = None
        start_time = time.time()
        
        # Keep track of progress tasks to cancel them at the end and prevent them from overwriting the summary embed
        progress_tasks = []

        try:
            async for message in source_channel.history(limit=None, after=after_obj, oldest_first=True):
                # Skip system messages (like user joins, pins, etc.)
                if message.is_system():
                    skipped_system += 1
                    continue

                # Skip bot's own messages
                if message.author == self.client.user:
                    skipped_bot += 1
                    continue

                if webhook:
                    try:
                        logger.info(f"[Forward] Attempting webhook for {message.id}...")
                        success, skipped = await asyncio.wait_for(self.send_via_webhook(webhook, message, guild_id=guild_id), timeout=15.0)
                        skipped_attachments += skipped
                        if success:
                            copied_webhook += 1
                        else:
                            raise Exception("Webhook internal logic failed.")
                    except (asyncio.TimeoutError, Exception) as e:
                        # Last resort: simple send
                        logger.info(f"[Forward] Webhook failed/timed out ({type(e).__name__}), attempting simple send for {message.id}...")
                        try:
                            content = f"**{message.author.display_name}:** {message.content}" if message.content else f"**{message.author.display_name}**"
                            await asyncio.wait_for(dest_channel.send(content=content, embeds=message.embeds if message.embeds else []), timeout=10.0)
                            copied_webhook += 1
                        except Exception as inner_e:
                            logger.warning(f"[Forward] Simple send failed: {inner_e}")
                else:
                    # No webhook available, simple send
                    try:
                        content = f"**{message.author.display_name}:** {message.content}" if message.content else f"**{message.author.display_name}**"
                        await asyncio.wait_for(dest_channel.send(content=content, embeds=message.embeds if message.embeds else []), timeout=10.0)
                        copied_webhook += 1
                    except Exception as e:
                        logger.warning(f"[Forward] Simple send (no webhook) failed: {e}")

                copied += 1
                last_msg_id = message.id

                # Rate limiting (Discord limits to 5 messages per 5 seconds per channel)
                logger.info(f"[Forward] Sleeping 1.2s for rate limit... (Msg {message.id})")
                await asyncio.sleep(1.2)

                # Dynamic progress update
                if copied == 1 or copied % update_interval == 0:
                    elapsed = time.time() - start_time
                    eta = self.format_eta(elapsed, copied, total_messages)
                    progress_embed = discord.Embed(
                        title=t('fwd_progress_title', guild_id=guild_id),
                        description=t('fwd_progress_desc', source=source_channel.mention, copied=copied, total=total_messages, eta=eta, guild_id=guild_id),
                        color=discord.Color.gold()
                    )
                    progress_embed.set_author(name=t('help_requested_by', user=interaction.user.name, guild_id=guild_id), icon_url=interaction.user.display_avatar.url)
                    progress_embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
                    try:
                        # Use create_task so rate limits on the edit don't pause the entire loop
                        logger.info(f"[Forward] Dispatching progress update task (Copied: {copied})")
                        task = asyncio.create_task(progress_msg.edit(embed=progress_embed))
                        progress_tasks.append(task)
                        # Cleanup finished tasks to prevent memory leak
                        progress_tasks = [t for t in progress_tasks if not t.done()]
                    except Exception as ex:
                        logger.warning(f"[Forward] Progress edit error: {ex}")
                
                logger.info(f"[Forward] Finished message {message.id}.")

        except Exception as e:
            logger.error(f"[Forward] FATAL ERROR IN LOOP: {e}")
            error_embed = discord.Embed(
                title=t('fwd_error_title', guild_id=guild_id),
                description=t('fwd_error_general', error=str(e), guild_id=guild_id),
                color=discord.Color.red()
            )
            if last_msg_id:
                error_embed.add_field(name=t('fwd_complete_last_id', guild_id=guild_id), value=f"`{last_msg_id}`", inline=False)
            error_embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
            await progress_msg.edit(embed=error_embed)
            return

        # Final summary embed
        summary_embed = discord.Embed(
            title=t('fwd_complete_title', guild_id=guild_id),
            description=t('fwd_complete_desc', copied=copied, source=source_channel.mention, dest=dest_channel.mention, guild_id=guild_id),
            color=discord.Color.green()
        )
        if copied_webhook > 0:
            summary_embed.add_field(name=t('fwd_complete_webhook', guild_id=guild_id), value=str(copied_webhook), inline=True)
        if skipped_bot > 0:
            summary_embed.add_field(name=t('fwd_complete_skipped_bot', guild_id=guild_id), value=str(skipped_bot), inline=True)
        if skipped_system > 0:
            summary_embed.add_field(name="System messages skipped", value=str(skipped_system), inline=True)
        if skipped_attachments > 0:
            summary_embed.add_field(name="", value=t('fwd_attachment_skipped', count=skipped_attachments, guild_id=guild_id), inline=False)
        if last_msg_id:
            summary_embed.add_field(name=t('fwd_complete_last_id', guild_id=guild_id), value=f"`{last_msg_id}`", inline=False)
        summary_embed.set_author(name=t('help_requested_by', user=interaction.user.name, guild_id=guild_id), icon_url=interaction.user.display_avatar.url)
        summary_embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
        
        logger.info(f"[Forward] Loop completed. Cancelling {len(progress_tasks)} pending progress tasks...")
        for task in progress_tasks:
            if not task.done():
                task.cancel()
                
        logger.info(f"[Forward] Sending final summary embed. Total copied: {copied}")
        try:
            await progress_msg.edit(embed=summary_embed)
            logger.info("[Forward] Summary embed edited successfully.")
        except Exception as e:
            logger.error(f"[Forward] Failed to edit summary embed: {e}")

    @app_commands.command(name="forwardmsg", description="Forward a specific message to another channel")
    @app_commands.describe(
        message_id="ID of the message to forward",
        channel="Destination channel",
        source_channel="Source channel where the message is (default: current channel)"
    )
    @app_commands.default_permissions(administrator=True)
    async def forwardmsg(self, interaction: discord.Interaction, message_id: str, channel: discord.TextChannel, source_channel: discord.TextChannel = None):
        """Forward a specific message to another channel using webhook fallback."""
        guild_id = interaction.guild.id if interaction.guild else None

        # Permission check
        if not interaction.user.guild_permissions.administrator:
            embed = discord.Embed(title=t('fwd_error_title', guild_id=guild_id), description=t('fwd_perm_error', guild_id=guild_id), color=discord.Color.red())
            return await interaction.response.send_message(embed=embed, ephemeral=True)

        await interaction.response.defer(ephemeral=False)

        # Same channel check
        if source_channel and source_channel.id == channel.id:
            embed = discord.Embed(title=t('fwd_error_title', guild_id=guild_id), description=t('fwd_same_channel', guild_id=guild_id), color=discord.Color.red())
            embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
            return await interaction.followup.send(embed=embed, ephemeral=True)

        # Validate message ID
        try:
            msg_id = int(message_id)
        except ValueError:
            embed = discord.Embed(title=t('fwd_error_title', guild_id=guild_id), description=t('fwd_invalid_msg_id', guild_id=guild_id), color=discord.Color.red())
            embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
            return await interaction.followup.send(embed=embed, ephemeral=True)

        # Resolve source_channel channel
        src = source_channel or interaction.channel

        # Fetch message
        try:
            message = await src.fetch_message(msg_id)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            embed = discord.Embed(
                title=t('fwd_error_title', guild_id=guild_id),
                description=t('fwd_error_fetch_msg', id=message_id, channel=src.mention, guild_id=guild_id),
                color=discord.Color.red()
            )
            embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
            return await interaction.followup.send(embed=embed, ephemeral=True)

        # Use webhook (or simple send as fallback)
        webhook = await self.get_or_create_webhook(channel)
        if webhook:
            success, skipped = await self.send_via_webhook(webhook, message, guild_id=guild_id)
            if success:
                embed = discord.Embed(
                    title=t('fwd_webhook_success_title', guild_id=guild_id),
                    description=t('fwd_webhook_success_desc', channel=channel.mention, guild_id=guild_id),
                    color=discord.Color.green()
                )
                embed.add_field(name="", value=t('fwd_fallback_notice', guild_id=guild_id), inline=False)
                if skipped > 0:
                    embed.add_field(name="", value=t('fwd_attachment_skipped', count=skipped, guild_id=guild_id), inline=False)
                embed.set_author(name=t('help_requested_by', user=interaction.user.name, guild_id=guild_id), icon_url=interaction.user.display_avatar.url)
                embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
                return await interaction.followup.send(embed=embed)

        # Last resort: simple send
        try:
            content = f"**{message.author.display_name}:** {message.content}" if message.content else f"**{message.author.display_name}**"
            await channel.send(content=content, embeds=message.embeds if message.embeds else [])
            embed = discord.Embed(
                title=t('fwd_webhook_success_title', guild_id=guild_id),
                description=t('fwd_webhook_success_desc', channel=channel.mention, guild_id=guild_id),
                color=discord.Color.green()
            )
            embed.add_field(name="", value=t('fwd_fallback_notice', guild_id=guild_id), inline=False)
            embed.set_author(name=t('help_requested_by', user=interaction.user.name, guild_id=guild_id), icon_url=interaction.user.display_avatar.url)
            embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
            return await interaction.followup.send(embed=embed)
        except Exception as e:
            embed = discord.Embed(
                title=t('fwd_error_title', guild_id=guild_id),
                description=t('fwd_error_general', error=str(e), guild_id=guild_id),
                color=discord.Color.red()
            )
            embed.set_footer(text=get_current_version(self.client, guild_id=guild_id))
            return await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(client):
    await client.add_cog(Forward_slash(client))
